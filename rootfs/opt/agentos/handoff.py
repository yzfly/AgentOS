"""One terminal task, one local Pi worker, one user decision for each effect."""
import contextlib, fcntl, json, os, platform, re, secrets, shutil, stat, subprocess, sys, tarfile, tempfile, time
from pathlib import Path
import workspace as ws
import pi_session as pi

URL='https://github.com/earendil-works/pi/releases/download/v0.73.1/pi-linux-x64.tar.gz'
FILES={'pi':pi.PI_SHA,
       'package.json':'f8355b4a90ef7892ff7c8ddfc377fb20e6703e843b78e9a87b77d619d76d6d56',
       'theme/light.json':'1d6b3ce3f89b5ccd0de423a0c7ef97a58df193a60ffd6592a3f414d559aabbdb',
       'theme/dark.json':'1d809f2794166584bf4fd8bea0c547f2c75483013fe367e00ccde961ec403c7d'}
BASE=Path.home()/'.local/share/agentos'
APP=BASE/'isolated-pi'/pi.VERSION
HISTORY=BASE/'handoffs'
LABELS={'comparison':'接续网页比较并新建 Markdown','expenses':'核对报销并新建工作簿','photos':'按修改月份移动照片'}
class Cancelled(Exception):pass
class Stale(ValueError):pass

def configure(parser):
    sub=parser.add_subparsers(dest='kind',required=True)
    sub.add_parser('status',help='检查隔离运行依赖')
    sub.add_parser('history',help='查看本账户最近 30 次交接')
    install=sub.add_parser('install',help='安装独立的 Pi 客户端，不替换已有 pi')
    install.add_argument('archive',nargs='?',help='~/agent 内的官方 pi-linux-x64.tar.gz，省略时提示下载')
    check=sub.add_parser('check',help='按交接编号复查文档或工作簿的 SHA-256')
    check.add_argument('id')
    undo=sub.add_parser('undo',help='撤销最近一批照片移动')
    undo.add_argument('id')
    import photo_cli
    photo_cli.undo_flags(undo)
    worker=sub.add_parser('pi',help='将指定任务交给隔离的 Pi 和本地模型')
    jobs=worker.add_subparsers(dest='kind',required=True)
    jobs.add_parser('ask',help='用一句话选择接续任务，稍后在本机指定材料')
    compare=jobs.add_parser('comparison',help=LABELS['comparison'])
    compare.add_argument('task',help='agentos compare list 中已读取、待核对的任务编号')
    compare.add_argument('target',help='工作目录下的新 .md 文件名')
    expense=jobs.add_parser('expenses',help=LABELS['expenses'])
    expense.add_argument('paths',nargs='+',help='CSV、XLSX 或票据图片、PDF')
    expense.add_argument('--template',default='')
    expense.add_argument('--period',default='')
    expense.add_argument('--output',dest='target',required=True)
    photos=jobs.add_parser('photos',help=LABELS['photos'])
    photos.add_argument('path',help='工作目录内的文件夹')
    photos.add_argument('--query',default='',help='只选名称匹配的照片')
    photos.add_argument('--voice',help='工作目录下的 WAV 口述指令，先校稿再查找')
    photos.add_argument('--engine',choices=['whisper','qwen'],default='whisper')

def dump(value):
    text=json.dumps(value,ensure_ascii=False,allow_nan=False)
    return ''.join(c if c.isprintable() else json.dumps(c)[1:-1] for c in text)

def show(text):
    print(text,file=sys.stderr,flush=True)

def confirm(message,word):
    show(message)
    if input('输入 '+word+' 确认，回车取消 > ')!=word:raise Cancelled

def private(folder):
    p=Path.home()
    for part in folder.relative_to(p).parts:
        p=p/part
        p.mkdir(mode=0o700,exist_ok=True)
        s=p.lstat()
        if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o022:
            raise ValueError('个人配置目录不安全，无法继续')
    return p

def status():
    return dict(client='pi',version=pi.VERSION,installed=(APP/'pi').is_file(),
                architecture=platform.machine(),isolationAvailable=os.access('/usr/bin/bwrap',os.X_OK),
                runtimeAvailable=(pi.RUNTIME/'ld-linux-x86-64.so.2').is_file(),
                model='local',tasks=list(LABELS),naturalLanguage=True,requiresInteractiveApproval=True,
                rawAgent='未纳入 AgentOS 授权管理')

def verify(root):
    private(root)
    for name,expected in FILES.items():
        f=root/name
        private(f.parent)
        with os.fdopen(os.open(f,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as stream:
            s=os.fstat(stream.fileno())
            if not stat.S_ISREG(s.st_mode) or s.st_size>120*1024**2 or pi.digest(stream)!=expected:
                raise ValueError('Pi 运行文件校验失败，未启动')
    return root/'pi'

def offline_pi(archive,confirm):
    import reimburse
    with contextlib.ExitStack() as stack:
        try:
            parent,name=stack.enter_context(reimburse.location(archive,extensions=('.tar.gz','.tgz')))
        except ValueError:
            raise ValueError('请填写 ~/agent 内的相对路径，例如 下载/pi.tgz。只支持 .tgz 和 .tar.gz 压缩包。') from None
        confirm('仅读取并校验 '+dump(archive)+'，只为本账户安装 Pi '+pi.VERSION,'INSTALL')
        try:
            fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
        except FileNotFoundError:
            raise ValueError('找不到离线包。请把文件放入 ~/agent，核对文件名和子目录后重试。') from None
        except PermissionError:
            raise ValueError('当前账户无法读取离线包。请检查文件权限或换一个文件。') from None
        except OSError:
            raise ValueError('无法打开离线包。请选择 ~/agent 内的普通文件，不支持链接。') from None
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError('请选择普通的 .tgz 或 .tar.gz 文件。')
            return os.fdopen(fd,'rb')
        except BaseException:
            os.close(fd)
            raise

def install(archive,confirm=confirm):
    import errno
    try:
        return _install(archive,confirm)
    except OSError as error:
        if error.errno in (errno.ENOSPC,errno.EDQUOT):
            raise ValueError('可用空间或账户配额不足。请先释放空间，再重试安装 Pi。') from None
        raise

def _install(archive,confirm):
    from http.client import HTTPException
    if platform.machine()!='x86_64':raise ValueError('本版隔离客户端仅支持 Linux x86_64')
    if os.path.lexists(APP):
        verify(APP)
        return status()
    private(APP.parent)
    if archive:
        source=offline_pi(archive,confirm)
    else:
        import urllib.request
        confirm('从 '+URL+' 下载约 44 MiB，仅为本账户安装 Pi '+pi.VERSION+'。校验 SHA-256 后提取约 112 MiB。','INSTALL')
        try:source=urllib.request.urlopen(URL,timeout=35)
        except (OSError,HTTPException):
            raise ValueError('下载 Pi 失败。请检查网络和代理后重试，也可以使用官方离线包。') from None
    with source,tempfile.TemporaryDirectory(dir=APP.parent) as tmp:
        folder=Path(tmp)
        package=folder/'package'
        with package.open('xb') as out:
            while True:
                try:buf=source.read(1024*1024)
                except (OSError,HTTPException):
                    if archive:raise ValueError('离线包读取中断。请检查文件后重试。') from None
                    raise ValueError('下载中断。请检查网络和代理后重试，也可以使用官方离线包。') from None
                if not buf:break
                if out.tell()+len(buf)>45540364:raise ValueError('安装包大小不符')
                out.write(buf)
        with package.open('rb') as f:
            if pi.digest(f)!=pi.ARCHIVE_SHA:raise ValueError('安装包校验失败，未安装')
        dest=private(folder/'verified')
        with tarfile.open(package,'r:gz') as tar:
            for name in FILES:
                member=tar.getmember('pi/'+name)
                if not member.isfile():raise ValueError('安装包类型不符')
                target=dest/name
                private(target.parent)
                with tar.extractfile(member) as inp,target.open('xb') as out:shutil.copyfileobj(inp,out)
                target.chmod(0o500 if name=='pi' else 0o400)
        verify(dest)
        os.rename(dest,APP)
    return status()

def iter_history():
    if not HISTORY.exists():return
    private(HISTORY)
    for path in sorted(HISTORY.glob('*.json'),reverse=True):
        if not re.fullmatch(r'\d{16,22}-[0-9a-f]{12}\.json',path.name):continue
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size>16384:continue
            row=json.loads(path.read_bytes())
        except (OSError,ValueError,RecursionError):continue
        if isinstance(row,dict) and row.get('id')==path.stem:yield row

def history():
    from itertools import islice
    return list(islice(iter_history(),30))

def record(row):
    private(HISTORY)
    file=HISTORY/(row['id']+'.json')
    data=dump(row).encode()
    if len(data)>16384:raise ValueError('交接记录过长')
    old=ws.revision(file.read_bytes()) if file.exists() and not file.is_symlink() else ''
    ws.atomic(file,data,old)
    fd=os.open(HISTORY,os.O_DIRECTORY|os.O_NOFOLLOW)
    try:os.fsync(fd)
    finally:os.close(fd)

def comparison(d):
    import compare_cli as cc,comparison as cp
    store=cc.tasks()
    target=d['target']
    if (not re.fullmatch(r'[^\\/\x00-\x1f]{1,100}\.md',target) or target.startswith('.') or
            target!=target.strip() or os.path.lexists(ws.ROOT/target)):
        raise ValueError('请指定工作目录内尚不存在的 .md 文件名')
    with cc.exclusive(store):
        key=cc.resolve(store,d['task'])
        original=store.load(key)
        if original['phase']!='review':raise ValueError('请先在 agentos compare 中完成来源读取并进入核对阶段')
        body=cp.render(original)
        preview=store.view(original)
    show('仅整理已保存的来源，不联网。请核对如下摘录、个人判断和时间。')
    show('\n'.join(''.join(c if c.isprintable() else '?' for c in line) for line in body.decode().splitlines()))
    def commit():
        with cc.exclusive(store):
            if store.load(key)!=original:raise Stale('原比较任务已变化，请重新核对')
            new=store.handle(dict(action='write',id=key,name=target,allow=True))
            item=new['files'][-1]
            if new['phase']!='done' or item['sha']!=ws.revision(body):raise ValueError('成果核验失败，请检查原任务')
        return dict(task=key,target=target,sha256=item['sha'],count=len(preview['sources']))
    return dict(task=key,target=target,revision=ws.revision(body)),commit

def expenses(d):
    import reimburse as ledger
    target=d['target']
    with ledger.location(target,True):pass
    if os.path.lexists(ws.ROOT/target):raise ValueError('目标已存在，请另选文件名')
    paths=d['paths']
    if len(paths)==1:params=dict(path=paths[0])
    else:params=dict(paths=paths)
    params.update(template=d['template'],period=d['period'])
    changes={}
    while True:
        review=ledger.review(params)
        params.update(revision=review['revision'],period=review['period'])
        for row in review['rows']:
            show(dump(dict(line=row['line'],status=row['status'],fields=row['value'],reason=row['reason'])))
        show('合计 '+dump(review['totals'])+'  待核对 '+str(review['pending'])+'  排除 '+str(review['excluded']))
        show('导出列 '+dump(review['columns']))
        cmd=input('输入行号和修改，如 3 amount 37.20、4 omit、5 keep，核对后输入 READY，回车取消 > ')
        if not cmd:raise Cancelled
        if cmd=='READY':
            if not review['pending'] and review['count']:break
            show('仍有未决行或没有可导出明细。')
            continue
        parts=cmd.split(maxsplit=2)
        line=parts[0] if parts else ''
        if len(parts)<2 or not any(str(row['line'])==line for row in review['rows']):continue
        op=parts[1]
        if op=='reset':changes.pop(line,None)
        elif op in ('keep','omit','auto'):changes.setdefault(line,{})['choice']=op
        elif op in ledger.FIELDS and len(parts)==3:changes.setdefault(line,{})[op]=ledger.clean(parts[2])
        else:continue
        params['changes']=changes
    plan=dict(target=target,revision=review['revision'],count=review['count'],totals=review['totals'],
              excluded=review['excluded'],template=review['template'],period=review['period'])
    params['expectedHeader']=review['templateHash']
    if review['program']:
        params['formatProof']=review['program']['proof']
        plan['version']=review['program']['version']
    def commit():
        try:ledger.snapshot(params)
        except (OSError,ValueError) as exc:raise Stale('原明细或模板发生变化，请重新核对。'+str(exc)) from exc
        result=ledger.export(dict(params,target=target))
        if ws.revision(ledger.read(target,limit=48*1024**2))!=result['sha256']:raise ValueError('写入后文件已变化，请先检查成果')
        return result
    return plan,commit

def photos(d):
    import photo_sort as ps
    if d['voice']:
        if d['voice']=='-':raise ValueError('请指定工作目录下的 WAV 文件')
        proc=subprocess.run(['/usr/local/bin/agentos','voice','transcribe',d['voice'],'--engine',d['engine']],
                            stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=160)
        if proc.returncode:raise ValueError('转写失败，请运行 agentos voice status，核对模型与录音')
        text=json.loads(proc.stdout)['text']
        show('仅在本地校对，不转交原始语音或文字。听写草稿 '+dump(text))
        text=input('输入修订后的指令，输入 OK 接受草稿，回车取消 > ').strip() or None
        if text is None:raise Cancelled
        if text=='OK':text=json.loads(proc.stdout)['text']
        if re.sub(r'[ ，。！,.!]', '',text) not in ('把这个文件夹里的照片按月份分好','按月整理照片','按月份整理照片'):
            show('仅接受“按月整理照片”等明确指令，范围由目录和 --query 指定。')
            raise ValueError('未确认按月整理照片，保留原件')
    data=ps.dispatch('photosPreview',dict(path=d['path'],query=d['query']))
    if data['limited'] or data['skipped']:raise ValueError('范围过大或含不可处理的文件，请缩小选择范围')
    if not data['rows']:raise ValueError('没有找到待整理照片，请核对文件夹或搜索词')
    params=dict(token=data['token'],months=[x['month'] for x in data['rows']])
    rows=ps.dispatch('photosPlan',params)
    show('按修改时间整理，时区 '+dump(data['zone'])+'。本次移动清单')
    for row in rows:show(dump(row))
    if not rows:raise ValueError('这些照片已经在对应的月份目录中')
    versions=[ps.identity(Path(r['source'])) for r in rows]
    def commit():
        try:
            if ps.dispatch('photosPlan',params)!=rows:raise Stale('移动清单发生变化')
        except (ValueError,OSError) as exc:raise Stale('照片或目标发生变化，请重新预览') from exc
        result=ps.dispatch('photosApply',dict(params,confirmed=rows,allow=True))
        if result['state']!='done' or result['rows']!=rows:raise ValueError('移动未完成，请核对整理记录')
        if [ps.identity(Path(r['target'])) for r in rows]!=versions:raise ValueError('移动后核对失败，请查看整理记录')
        return dict(move=result['id'],count=len(rows))
    return dict(scope=data['scope'],count=len(rows),revision=ws.revision(dump(rows).encode())),commit

@contextlib.contextmanager
def local_model(owner=None):
    import quickchat, services, profiles
    if any(Path('/run/agentos',p).exists() for p in ('host-chat','chat-shared')):
        raise ValueError('交接仅支持本账户的本地推理服务')
    sock=quickchat.endpoint(Path(os.environ.get('XDG_RUNTIME_DIR','')))
    session=None
    try:
        if not os.path.lexists(sock):
            if not any(services.installed(p.key) for p in profiles.CHOICES.values()):
                raise ValueError('请先安装本地对话模型，可用 agentos call models 查看，或运行 agentos model install 0.6b')
            show('正在启动本地对话模型…')
            if owner is None:
                session=services.Session()
                session.start_chat(wait=True)
            else:
                if owner.host or owner.link_mode:raise ValueError('交接仅支持本账户的本地推理服务')
                owner.start_chat(wait=True)
        info=sock.lstat()
        if not stat.S_ISSOCK(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:
            raise ValueError('模型地址权限异常')
        yield lambda req:pi.generate(sock,req)
    finally:
        if session:session.close()

def receipt(key):
    private(HISTORY)
    if not re.fullmatch(r'[0-9]{16,22}-[0-9a-f]{12}',key):raise ValueError('请核对交接编号')
    file=HISTORY/(key+'.json')
    if file.is_symlink() or not file.is_file() or file.stat().st_size>16384:raise ValueError('交接记录不可用')
    row=json.loads(file.read_bytes())
    if not isinstance(row,dict) or row.get('id')!=key:raise ValueError('交接记录编号异常')
    return row

def check(key):
    import reimburse
    row=receipt(key)
    if row.get('kind') not in ('comparison','expenses') or row.get('state')!='done':
        raise ValueError('仅可复查已完成的文档与工作簿')
    result=row['result']
    data=reimburse.read(result['target'],extensions=('.md','.xlsx'),limit=48*1024**2)
    actual=ws.revision(data)
    return dict(id=key,target=result['target'],expected=result['sha256'],current=actual,verified=actual==result['sha256'])

def undo(key,keep_both=False,defer=False):
    import photo_sort as ps,photo_cli
    from pi_desktop import Desk
    row=receipt(key)
    move=row.get('result',{}).get('move') if isinstance(row.get('result'),dict) else None
    if not move or row.get('kind')!='photos' or row.get('state') not in ('done','partial','deferred','undoing'):
        raise ValueError('请核对可撤销的照片交接编号')
    current=photo_cli.history(move)
    if ws.revision(dump(current['rows']).encode())!=row.get('remainingRevision',row['plan']['revision']):
        raise ValueError('整理记录已变化，请检查照片整理历史')
    options=photo_cli.confirm_undo(current,keep_both,defer)
    # dispatch already holds the same per-account handoff lock as Desk.undo.
    result=Desk.restore(ps,dict(move=move,receipt=key,approved=True,**options))
    for item in result.get('recovered',[]):show(dump(item))
    if result['state']!='undone' and not defer:
        for item in result['recovery']:show(dump(item))
        if any('alternate' in r for r in result['recovery']):
            show('核对重名照片后可用 agentos handoff undo '+key+' --keep-both')
        if result['state']=='partial':show('稍后处理可用 agentos handoff undo '+key+' --defer')
        raise ValueError('仍有照片未恢复，请检查文件后重试撤销')
    return receipt(key)

def select_inputs(kind):
    show('Pi 建议 · '+LABELS[kind]+'。如果理解有误，请直接回车取消。路径相对于 ~/agent。')
    def field(label):
        value=input(label+' > ').strip()
        if not value:raise Cancelled
        return value
    if kind=='comparison':
        params=dict(task=field('比较任务编号'),target=field('文档名 .md'))
    elif kind=='expenses':
        params=dict(paths=[field('报销明细文件')],template=input('已启用的公司格式，可留空 > ').strip(),
                    period='',target=field('工作簿名 .xlsx'))
    else:
        params=dict(path=field('照片目录'),query=input('文件名包含，可留空选择整个目录 > ').strip(),voice=None)
    confirm('仅允许本机读取以下材料并预览，写入前另行核对。'+dump(params),'READ')
    return params

def conduct(d,exe,complete,intent=None):
    kind=d['kind']
    row=dict(id=str(time.time_ns())+'-'+secrets.token_hex(6),client='pi',version=pi.VERSION,
             kind=kind,state='requested')
    record(row)
    def action(task):
        try:
            if (kind!='ask' and task!=kind) or task not in LABELS or row['state']!='requested':raise ValueError('任务不匹配')
            row.update(state='review',kind=task)
            record(row)
            params=select_inputs(task) if kind=='ask' else d
            plan,commit={'comparison':comparison,'expenses':expenses,'photos':photos}[task](params)
            row['plan']=plan
            confirm('仅批准本次操作 · '+LABELS[task]+' '+dump(plan),'MOVE' if task=='photos' else 'CREATE')
            row['state']='committing'
            record(row)
            row['result']=commit()
            row['state']='done'
            record(row)
            return dict(verified=True,kind=task,count=row['result']['count'])
        except (Cancelled,EOFError,KeyboardInterrupt):
            row['state']='check' if row['state']=='committing' else 'cancelled'
        except Stale as error:
            row['state']='rejected'
            show(dump(str(error)))
        except Exception as error:
            row['state']='check' if row['state'] in ('committing','done') else 'rejected'
            if isinstance(error,(ValueError,OSError)):show(dump(str(error)))
            else:show('任务核对失败 · '+type(error).__name__)
        record(row)
        return dict(verified=False,state=row['state'])
    try:
        pi.run(exe,kind,action,complete,intent=intent)
    except (OSError,ValueError,KeyboardInterrupt) as error:
        if row['state']=='done':show('Pi 会话已断开，本次成果已由系统核验。')
        elif isinstance(error,KeyboardInterrupt):show('已中止会话')
        else:show(dump(str(error)))
    if row['state']=='done':return row
    if row['state'] in ('requested','review'):
        row['state']='rejected'
        record(row)
        raise ValueError('未收到有效申请，未执行。请检查本机模型能否调用工具')
    if row['state']=='cancelled':raise Cancelled
    if row['state']=='check':raise ValueError('写入状态待核对，请查看原任务和文件，勿重复提交 · '+row['id'])
    raise ValueError('未通过核对，未执行')

def dispatch(d):
    k=d['kind']
    if k=='status':return status()
    if k=='history':return history()
    if k=='check':return check(d['id'])
    if not all(f.isatty() for f in (sys.stdin,sys.stdout,sys.stderr)):
        raise ValueError('请在交互终端亲自确认，管道不能批准操作')
    if os.environ.get('AGENTOS_HEADLESS')!='1':raise ValueError('请在纯终端会话中运行交接')
    if k=='install':return install(d['archive'])
    fd=os.open(private(HISTORY),os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise ValueError('本账户有交接进行中，请稍后重试') from None
        if k=='undo':return undo(d['id'],d.get('keep_both'),d.get('defer'))
        if not status()['installed']:raise ValueError('请先使用 agentos handoff install 安装专用客户端')
        exe=verify(APP)
        intent=None
        if k=='ask':
            show('可接续网页比较、处理报销或整理照片。只描述一件事，文件名和私人信息留到下一步。')
            intent=input('你想完成什么 > ').strip()
            if not intent:raise Cancelled
            if len(intent.encode())>1200 or not intent.isprintable():raise ValueError('请简要描述一项任务')
            confirm('允许隔离的 Pi 和本地模型读取这句话并建议任务。材料和写入另行确认。'+dump(intent),'SHARE')
        else:
            show(LABELS[k]+' · 工作目录 ~/agent · '+dump({key:v for key,v in d.items() if key not in ('op','kind')}))
            confirm('允许系统读取所选材料并生成预览。隔离的 Pi 与本机模型仅接收任务类别、执行状态与数量。写入前另行确认。','SHARE')
        with local_model() as complete:return conduct(d,exe,complete,intent)
    finally:os.close(fd)

def run(d):
    try:
        data=dispatch(d)
        if isinstance(data,dict) and data.get('state')=='done':
            receipt=data['result']
            if 'move' in receipt:
                show('已核对 '+str(receipt['count'])+' 个新位置，可撤销 · agentos handoff undo '+data['id'])
            else:show('已创建并核对 ~/agent 下的 '+dump(receipt['target']))
        if isinstance(data,dict) and data.get('state')=='undone':show('照片已恢复到原目录，重名照片已改名。' if data.get('renamed') else '这批照片已恢复原位。')
        print(dump(data))
        if d['kind']=='check' and not data['verified']:
            show('文件已变化，当前版本与交付时不同。')
            return 1
    except (Cancelled,EOFError,KeyboardInterrupt):
        show('已取消，未批准新的操作。')
        return 2
