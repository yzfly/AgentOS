"""One live Pi request per account. Only the desktop can supply a material selection or approve a write."""
import fcntl,os,secrets,threading,time
from pathlib import Path
import handoff as h
import pi_session as pi
import workspace as ws

TTL=300

def verify_file(result):
    import reimburse
    data=reimburse.read(result['target'],extensions=('.md','.xlsx'),limit=48*1024**2)
    if ws.revision(data)!=result['sha256']:raise ValueError('成果已经变化，请核对原文件')

def effect(session,kind,d):
    """Bind the final confirmation to the selected task and the exact reviewed version."""
    if kind=='comparison':
        import comparison
        store=session.comparison_tasks()
        key=d['id']
        with store.lock:
            t=store.handle(dict(action='get',id=key))
            if t['phase']!='review' or t['log']!=d['log']:raise ValueError('任务有更新，请重新核对')
            original=store.load(key)
            digest=ws.revision(comparison.render(original))
        target=d['name']
        def save():
            with store.lock:
                if store.load(key)!=original:raise h.Stale('比较内容发生变化，请重新核对')
                reply=store.handle(dict(action='write',id=key,name=target,allow=True))
            if reply['phase']!='done' or reply['files'][-1]['sha']!=digest:raise ValueError('请核对实际保存的文件')
            result=dict(task=key,target=reply['files'][-1]['path'],sha256=digest,count=len(t['sources']))
            verify_file(result)
            return reply,result
        return dict(task=key,target=target,revision=digest),save
    if kind=='expenses':
        import reimburse as ledger
        if not d.get('revision'):raise ValueError('请先核对原始版本')
        review=ledger.review(d)
        if review['pending'] or not review['count']:raise ValueError('请完成报销核对')
        target=d['target']
        with ledger.location(target,True):pass
        plan=dict(target=target,count=review['count'],revision=review['revision'],template=review['template'],
                  period=review['period'],excluded=review['excluded'],totals=review['totals'])
        if review['program']:plan['version']=review['program']['version']
        def export():
            result=ledger.export(d)
            verify_file(result)
            return result,result
        return plan,export
    if kind=='photos':
        import photo_sort as ps
        args=dict(token=d['token'],months=d['months'])
        rows=ps.dispatch('photosPlan',args)
        if not rows or rows!=d['confirmed']:raise ValueError('照片清单有变，请刷新')
        versions=[ps.identity(Path(r['source'])) for r in rows]
        def move():
            reply=ps.dispatch('photosApply',dict(args,confirmed=rows,allow=True,low=d.get('low') is True,checkpoint=True))
            if (reply['state']!='done' or reply['rows']!=rows or
                    [ps.identity(Path(r['target'])) for r in rows]!=versions):
                raise ValueError('移动后核对失败，请查看照片整理记录')
            return reply,dict(move=reply['id'],count=len(rows))
        return dict(count=len(rows),revision=ws.revision(h.dump(rows).encode())),move
    raise ValueError('未知任务')

class Desk:
    def __init__(self,session):
        self.session=session
        self.lock=threading.RLock()
        self.job=None
        self.installing=False

    def handle(self,op,d):
        if op=='piDeskStatus':
            import profiles,quickchat,services
            sock=quickchat.endpoint(Path(os.environ.get('XDG_RUNTIME_DIR','')))
            ready=sock.is_socket() or any(services.installed(p.key) for p in profiles.CHOICES.values())
            return dict(h.status(),modelReady=ready,tasks=list(pi.KINDS),installing=self.installing,sha=pi.ARCHIVE_SHA,url=h.URL,
                        localOnly=not self.session.host and not self.session.link_mode)
        if op=='piDeskHistory':return h.history()
        if op=='piDeskCheck':return h.check(d['id'])
        if op=='piDeskInstall':
            if d.get('approved') is not True or d.get('sha')!=pi.ARCHIVE_SHA:raise ValueError('需要确认本次安装来源及版本')
            with self.lock:
                if self.installing:raise ValueError('正在安装中')
                self.installing=True
            try:return h.install(d.get('archive') or None,confirm=lambda message,word:None)
            finally:self.installing=False
        if op=='piDeskUndo':return self.undo(d)
        with self.lock:
            if op=='piDeskStart':return self.start(d)
            j=self.job
            if not j or j.key!=d.get('id'):raise ValueError('申请已失效，请重新交接')
            if op=='piDeskPoll':return j.view()
            if op=='piDeskCancel':
                j.cancel()
                return j.view()
            if op=='piDeskCommit':return j.commit(d)
        raise ValueError('未知交接操作')

    def start(self,d):
        if d.get('approved') is not True:raise ValueError('未确认交接')
        kind=d.get('kind')
        intent=d.get('intent')
        if kind=='ask':
            if not isinstance(intent,str) or not intent.strip() or not intent.isprintable() or len(intent.encode())>1200:
                raise ValueError('请用一句话描述一件事')
        elif kind not in pi.KINDS or intent is not None:raise ValueError('请选择一个可交接任务')
        if self.session.host or self.session.link_mode:raise ValueError('交接仅支持本账户的本地推理服务')
        if self.job:self.job.view()
        if self.job and self.job.live():raise ValueError('已有任务在等待处理，请先完成或取消')
        if not h.status()['installed']:raise ValueError('请先安装 Pi')
        self.job=Job(self,kind,d.get('task'))
        threading.Thread(target=self.job.work,args=(intent,),daemon=True).start()
        return self.job.view()

    def undo(self,d):
        import photo_sort as ps
        if d.get('approved') is not True:raise ValueError('需要本人确认撤销')
        with self.lock:
            fd=os.open(h.private(h.HISTORY),os.O_DIRECTORY|os.O_NOFOLLOW)
            try:
                try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError:raise ValueError('请先结束正在进行的交接') from None
                return self.restore(ps,d)
            finally:os.close(fd)

    @staticmethod
    def restore(ps,d):
        current=ps.dispatch('photosHistory',dict(move=d['move']))
        if not current or current['id']!=d['move']:raise ValueError('照片记录已变化，请刷新')
        row=next((r for r in h.iter_history() if r.get('kind')=='photos' and
            isinstance(r.get('result'),dict) and r['result'].get('move')==d['move']),None)
        if d.get('receipt') and (not row or row['id']!=d['receipt']):raise ValueError('交接记录已变化')
        if 'review' in d and current.get('review')!=d['review']:
            raise ValueError('恢复清单已变化，请重新核对')
        if 'defer' in d and (not d.get('review') or 'alternates' in d or d['defer'] is not True or current['state']!='partial'):
            raise ValueError('请先核对待恢复的照片')
        if 'alternates' in d:
            expected=[r for r in current.get('recovery',[]) if 'alternate' in r]
            if not expected or d['alternates']!=expected:raise ValueError('恢复清单已变化，请重新核对')
        if row:
            expected=row.get('remainingRevision') or row['plan']['revision']
            if ws.revision(h.dump(current['rows']).encode())!=expected:
                raise ValueError('照片清单有变，请刷新')
            if 'defer' not in d:
                row['state']='undoing'
                h.record(row)
        recovery={k:d[k] for k in ('alternates','defer','review') if k in d}
        reply=ps.dispatch('photosUndo',dict(id=d['move'],approved=True,**recovery))
        if row:
            row['state']=reply['state']
            if reply.get('recovered'):row['renamed']=len(reply['recovered'])
            if row['state'] in ('partial','deferred'):row['remainingRevision']=ws.revision(h.dump(reply['rows']).encode())
            else:row.pop('remainingRevision',None)
            h.record(row)
        return reply

class Job:
    def __init__(self,desk,kind,task):
        self.desk=desk
        self.session=desk.session
        self.kind=kind
        self.task=task
        self.key=str(time.time_ns())+'-'+secrets.token_hex(6)
        self.stop=threading.Event()
        self.finished=threading.Event()
        self.row=dict(id=self.key,kind=kind,client='pi',version=pi.VERSION,origin='desktop',state='requested')
        self.error=''
        self.deadline=time.monotonic()+TTL
        self.fd=None

    def live(self):return self.row['state'] in ('requested','review','committing')

    def view(self):
        if self.live() and (time.monotonic()>=self.deadline or self.session.abort.is_set()):
            self.cancel('交接已过期，保留核对内容')
        return dict(id=self.key,kind=self.row['kind'],state=self.row['state'],error=self.error,remainingMs=max(0,int((self.deadline-time.monotonic())*1000)))

    def release(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd=None

    def close(self,state,error=''):
        self.error=error
        self.row['state']=state
        try:h.record(self.row)
        finally:
            self.finished.set()
            self.release()

    def cancel(self,error=''):
        if self.live():
            self.stop.set()
            self.close('cancelled',error)

    def action(self,task):
        with self.desk.lock:
            if (self.view()['state']!='requested' or task not in pi.KINDS or
                    (self.kind!='ask' and task!=self.kind)):return dict(verified=False)
            self.row.update(kind=task,state='review')
            h.record(self.row)
        while not self.finished.wait(.3):
            with self.desk.lock:self.view()
        if self.row['state']=='done':
            return dict(verified=True,kind=task,count=self.row['result']['count'])
        return dict(verified=False,state=self.row['state'])

    def work(self,intent):
        error='Pi 没有申请支持的操作。请改写目标或使用内置助手。'
        try:
            with self.desk.lock:
                if not self.live():return
                self.fd=os.open(h.private(h.HISTORY),os.O_DIRECTORY|os.O_NOFOLLOW)
                try:fcntl.flock(self.fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError:raise ValueError('其他会话正在交接，请稍后重试') from None
                h.record(self.row)
            exe=h.verify(h.APP)
            if self.stop.is_set():return
            with h.local_model(self.session) as complete:
                if not self.stop.is_set():
                    pi.run(exe,self.kind,self.action,complete,intent=intent,cancel=self.stop)
        except (ValueError,OSError) as exc:error=str(exc)
        except Exception:error='Pi 会话异常，请检查本地模型和隔离环境'
        finally:
            with self.desk.lock:
                if self.live():self.close('rejected',error)
                self.release()

    def commit(self,d):
        if (self.view()['state']!='review' or d.get('approved') is not True
                or d.get('kind')!=self.row['kind']):raise ValueError('本次交接未批准或已过期，请重新核对')
        if self.task and d['args'].get('id')!=self.task:raise ValueError('原任务已切换，请重新交接')
        try:
            plan,apply=effect(self.session,self.row['kind'],d['args'])
            self.row.update(state='committing',plan=plan)
            h.record(self.row)
            reply,self.row['result']=apply()
            self.close('done')
            return reply
        except Exception as exc:
            if self.live():
                uncertain=self.row['state']=='committing' and not isinstance(exc,h.Stale)
                self.close('check' if uncertain else 'rejected',str(exc))
            raise
