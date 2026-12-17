"""Local comparison tasks. Account-private checkpoints and read-only source evidence."""
from pathlib import Path
from datetime import datetime,timezone
from html.parser import HTMLParser
from urllib.parse import urlsplit,quote
import http.client,ipaddress,json,os,re,socket,ssl,threading,uuid
import time,power_tasks,battery,network,workspace,compare_plan,public_https

SAMPLES={
 'north':('北岸公园 · 游客指南','日票 68 元','开放时间 09:00–17:00'),
 'notice':('北岸公园 · 售票公告','日票 78 元','开放时间 09:00–17:00'),
 'gallery':('松林美术馆','门票 免费','预约入场'),
 'museum':('城市博物馆','门票 20 元','停车费 5 元'),
 'public':('海湾渡轮 · 码头公告','首班 07:30','票价 12 元'),
 'member':('海湾渡轮 · 会员区','请登录后查看','<input type=password>')}
GUIDE=[
 dict(id='read.public',title='读取公开网页',input='2–8 个 HTTPS 地址或内置示例',output='正文摘录、链接和访问时间',level=1,cost='示例离线，网页每页最多 1 MiB，免模型与 GPU',error='重定向、登录页或不可达时更换来源',check='逐项展开原文',version='1',source='系统',status='实验',device='Linux'),
 dict(id='compare.quote',title='按字段比较',input='1–6 个关键词',output='逐字摘录、差异和缺项',level=0,cost='本地 CPU，无需网络',error='没有匹配项时调整关键词',check='与快照逐字比对',version='1',source='系统',status='实验',device='Linux'),
 dict(id='write.md',title='保存比较文档',input='已核对的摘录与个人结论',output='工作目录中的 Markdown 文档',level=2,cost='本地文件，无需网络',error='重名另存，空间不足保留任务',check='保存后读回，校验 SHA-256',version='1',source='系统',status='实验',device='Linux')]

def now():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def sample(key):return 'sample://'+key
def validate(url):
    if url in map(sample,SAMPLES):return
    u=urlsplit(url)
    if (u.scheme!='https' or not u.hostname or u.port not in (None,443) or '@' in u.netloc or
        u.fragment or len(url)>1000 or re.search(r'[\s\\<>"\x00-\x1f\x7f]',url) or
        not re.fullmatch(r'[a-zA-Z0-9.-]+',u.hostname)):
        raise ValueError('仅支持不含账号和片段的公开 HTTPS 地址，请勿提供私密链接')
    try:ip=ipaddress.ip_address(u.hostname)
    except ValueError:return
    if not ip.is_global or ip.is_multicast:raise ValueError('不读取本地或内网地址')

def fetch(url):
    validate(url)
    if url.startswith('sample://'):
        title,*paras=SAMPLES[url[9:]]
        return '<title>'+title+'</title>'+''.join('<p>'+p+'</p>' for p in paras)
    u=urlsplit(url)
    conn=public_https.connection(u.hostname)
    try:
        target=quote(u.path or '/',safe='/%:@-._~')+('?' + quote(u.query,safe='/%+=&:?') if u.query else '')
        conn.request('GET',target,headers={'Accept':'text/html,text/plain','User-Agent':'AgentOS/0.16'})
        with conn.getresponse() as r:
            if r.status in (401,403):raise PermissionError
            if 300<=r.status<400:raise ValueError('页面跳转，需确认最终网址')
            if r.status in (408,502,503,504):raise public_https.TemporaryFailure('网页暂时无法访问 · HTTP '+str(r.status))
            if r.status!=200:raise ValueError('网页未返回正文 · HTTP '+str(r.status))
            if r.headers.get_content_type() not in ('text/plain','text/html') or r.headers.get('Content-Disposition'):
                raise ValueError('未读取附件或其他文件')
            # A bounded HTTPResponse.read may silently return a partial body at EOF.
            expected=getattr(r,'length',None)
            data=r.read(1048577)
            if len(data)>1048576:raise ValueError('页面超过 1 MiB')
            if type(expected) is int and len(data)!=expected:
                raise public_https.TemporaryFailure('网页传输中断，未收到完整正文')
            return data.decode(r.headers.get_content_charset() or 'utf-8',errors='replace')
    finally:conn.close()

class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines=[]
        self.buf=[]
        self.hide=0
        self.title=''
        self.login=False
    def flush(self):
        s=' '.join(''.join(self.buf).split())
        if s:self.lines.append(s)
        self.buf=[]
    def handle_starttag(self,tag,attrs):
        if tag=='input' and (dict(attrs).get('type') or '').lower()=='password':self.login=True
        if tag in ('script','style','noscript','template','svg','textarea','select','button'):self.hide+=1
        if tag in ('p','li','tr','br','h1','h2','h3','div','section','title'):self.flush()
        if tag in ('td','th'):self.buf.append(' ')
    def handle_endtag(self,tag):
        if tag in ('script','style','noscript','template','svg','textarea','select','button'):self.hide=max(0,self.hide-1)
        if tag=='title':
            self.title=' '.join(''.join(self.buf).split())[:100]
            self.buf=[]
        if tag in ('p','li','tr','h1','h2','h3','div','section'):self.flush()
    def handle_data(self,s):
        if not self.hide:self.buf.append(s)
def read(url,*,snapshot=None,visited=None):
    row=dict(url=url,title=url,lines=[],error='',time=visited or now())
    try:
        parser=Text()
        if snapshot is None:body=fetch(url)
        else:
            if not isinstance(snapshot,bytes) or len(snapshot)>1048576:raise ValueError('网页超过 1 MiB')
            body=snapshot.decode('utf-8-sig')
            row['browser']=True
        parser.feed(body);parser.close();parser.flush()
        row['title']=parser.title or urlsplit(url).hostname
        if parser.login:raise PermissionError
        if not parser.lines:raise ValueError('没有可读取的静态正文')
        row['lines']=[x[:500] for x in parser.lines[:160]]
        row['limited']=len(parser.lines)>160 or any(len(x)>500 for x in parser.lines[:160])
    except PermissionError:row['error']='需要登录或无权访问，已跳过'
    except ssl.SSLCertVerificationError:row["error"]="网页证书验证失败，已停止读取。请核对网址和系统时间"
    except ssl.SSLError:row['error']='网络或证书异常，请检查连接后重试'
    except public_https.TemporaryFailure as e:row.update(error=str(e),retryable=True)
    except ValueError as e:row['error']=str(e)
    except (OSError,http.client.HTTPException):
        row.update(error='网络连接中断或暂时不可用，请检查连接后重试',retryable=True)
    except LookupError:row['error']='无法识别网页编码'
    return row

def value_for_label(term,cell):
    """Short display next to a visible label. Never change a stored quotation."""
    # Require a complete label followed by whitespace or a colon. Do not strip
    # qualifiers, units, signs or numbers (e.g. '日票价', '票价-5', '票价（儿童）').
    n=len(term)
    if cell[:n].casefold()!=term.casefold():return cell
    sep=re.match(r'(?:\s*[:：]\s*|\s+)',cell[n:])
    if not sep:return cell
    value=cell[n+sep.end():]
    return value if value.strip() else cell

def fact_line(term,cell):
    # Preserve the source's own spelling, colon and spacing in standalone text.
    if value_for_label(term,cell)!=cell or cell.casefold()==term.casefold():return cell
    return term+'　'+cell

def snapshot_id(row):
    # The line numbers belong to this version of the source and its decisions.
    return workspace.revision(json.dumps(row,ensure_ascii=False,sort_keys=True).encode())[:20]

def matches(row,field):
    """One-based positions, keeping the first occurrence of identical text."""
    found={}
    for n,line in enumerate(row['lines'],1):
        if field.casefold() in line.casefold():
            found.setdefault(line,n)
    return list(found.values())

def facts(t):
    result=[]
    for source in t['sources']:
        cells,options,selected,pending=[],[],[],[]
        for term in t['fields']:
            candidates=matches(source,term)
            choice=source.get('picks',{}).get(term)
            if choice is not None and choice!=0 and choice not in candidates:
                raise ValueError('原文已变化，请重新读取该页')
            options.append(candidates)
            selected.append(choice)
            if choice is None and len(candidates)>1:
                pending.append(term)
                cells.append('待核对')
            elif choice==0 or not candidates:
                cells.append('未找到')
            else:
                cells.append(source['lines'][(choice or candidates[0])-1])
        values=[value_for_label(k,v) for k,v in zip(t['fields'],cells)]
        result.append(dict(**source,cells=cells,values=values,excluded=source['url'] in t['exclude'],
                           matches=options,choices=selected,pending=pending,snapshot=snapshot_id(source)))
    return result

def safe(text):
    return re.sub(r'([\\\x60*{}\[\]()<>!#|_~&])',r'\\\1',' '.join(text.split()))
def retry_pages(t):
    failures=t.get('refreshFailures',{})
    return [x['url'] for x in t['sources'] if x['url'] not in t['exclude']
            and x['url'].startswith('https://')
            and (x if x['error'] else failures.get(x['url'],{})).get('retryable') is True]

def refresh_note(failure):
    return '更新失败，沿用旧快照 · '+failure['time']+' · '+failure['error']

def interrupt_refresh(t):
    url=t.pop('readingUrl',None)
    if url and any(x['url']==url and not x['error'] for x in t['sources']):
        t.setdefault('refreshFailures',{})[url]=dict(time=now(),error='上次读取中断',retryable=True)

def render(t):
    rows=facts(t)
    if not any(not x['excluded'] and not x['error'] for x in rows):raise ValueError('请先读取至少一个可用来源')
    if any(x['pending'] and not x['excluded'] for x in rows):
        raise ValueError('同一页有多条匹配，请先逐项选择原文或标为未找到')
    lines=['# '+safe(t['goal']),'','系统按关键词摘录公开正文，差异需人工判断。','']
    for i,x in enumerate(rows,1):
        url=x['url']
        lines+=['## '+str(i)+' · '+safe(x['title']),'']
        if url.startswith('sample://'):lines+=['内置示例 · '+url+' · '+x['time']]
        elif x.get('copySha256'):
            lines+=['[本人关联的网址](<'+url+'>) · 网页副本，网址未经核验 · 导入时间 '+x['time'],
                    '副本 SHA-256 '+x['copySha256']]
        else:lines+=['[来源网页](<'+url+'>) · '+x['time']+(' · 浏览器快照' if x.get('browser') else '')]
        if x['excluded']:lines+=['已由本人排除']
        elif x['error']:lines+=['未找到 · '+safe(x['error'])]
        else:
            failure=t.get('refreshFailures',{}).get(url)
            if failure:lines.append(safe(refresh_note(failure)))
            if x.get('limited'):lines+=['仅核对了部分正文']
            for term,cell,pick in zip(t['fields'],x['cells'],x['choices']):
                note='' if pick is None else (' （所选快照第 '+str(pick)+' 行）' if pick else ' （已手动标记）')
                lines+=['- '+safe(fact_line(term,cell))+note]
        lines.append('')
    lines+=['## 我的判断','',*(safe(line) for line in t['notes'].splitlines()),'','未登录、未提交、未上传。本次授权已结束。','']
    return '\n'.join(lines).encode()

def terms(data):
    values=list(dict.fromkeys(s.strip() for s in data if s.strip()))
    if not 1<=len(values)<=6 or any(len(x)>40 for x in values):raise ValueError('填写 1–6 个比较关键词，每项最多 40 字')
    return values

class Tasks:
    def __init__(self,abort,folder=None):
        self.folder=folder or Path.home()/'.local/share/agentos/comparisons'
        self.folder.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.lock=threading.RLock()
        self.active={}
        self.abort=abort
    def path(self,key):
        if not re.fullmatch('[0-9a-f]{32}',key):raise ValueError('无效的任务编号')
        return self.folder/(key+'.json')
    def save(self,t,event,*,fresh=False):
        t['log'].append([now(),event])
        p=self.path(t['id'])
        workspace.atomic(p,json.dumps(t,ensure_ascii=False).encode(),workspace.revision(p.read_bytes()) if not fresh and p.exists() else '')
        fd=os.open(self.folder,os.O_DIRECTORY|os.O_RDONLY)
        try:os.fsync(fd)
        finally:os.close(fd)
    def load(self,key):
        t=json.loads(self.path(key).read_text())
        if 'refreshFailures' not in t:
            # Older tasks kept unsuccessful refreshes only in their activity history.
            failures={}
            for stamp,event in t['log']:
                if event.startswith('更新失败，保留原文 · '):
                    url=event[len('更新失败，保留原文 · '):]
                    if url in t['urls']:failures[url]=dict(time=stamp,error='旧版未记录失败原因')
                elif event.startswith('已读取 · '):
                    failures.pop(event[len('已读取 · '):],None)
            t['refreshFailures']=failures
        if t['phase']=='reading' and key not in self.active:
            interrupt_refresh(t)
            t['phase']='paused'
            self.save(t,'上次会话已结束，读取许可已失效')
        if t['phase']=='writing':
            f=t['pending']
            p=workspace.ROOT/f['path']
            if p.is_file() and not p.is_symlink() and p.stat().st_size<=workspace.MAX_TEXT and workspace.revision(p.read_bytes())==f['sha']:
                t['files'].append(f);t['phase']='done'
                t.pop('draftName',None)
                self.save(t,'成果已写入并读回核验，写入许可已结束')
            else:
                t['phase']='review'
                self.save(t,'未确认上次写入，保留原件并等待核对')
        return t
    def view(self,t):
        rows=facts(t)
        for x in rows:x.pop('lines')
        differences=[term for i,term in enumerate(t['fields']) if len({x['values'][i] for x in rows if not x['excluded'] and not x['error'] and term not in x['pending'] and x['cells'][i]!='未找到'})>1]
        return dict(t,sources=rows,differences=differences,retryableUrls=retry_pages(t))
    def import_page(self,d,url,data,visited):
        """Accept only the committed WebKit resource passed by the trusted desktop."""
        validate(url)
        if not isinstance(data,bytes) or not data:raise ValueError('没有可用的网页内容')
        if not url.startswith('https://') or '?' in url or d.get('allow') is not True or d.get('url')!=url:
            raise ValueError('需要本人确认本次网页快照')
        with self.lock:
            if self.abort.is_set():raise ValueError('会话已结束')
            if d.get('id'):
                t=self.load(d['id'])
                if t['phase'] in ('done','reading','writing') or len(t['log'])!=d.get('revision'):
                    raise ValueError('任务已变化，请重新选择')
                self.allow_replacement(t,url,d.get('replaceSnapshot'))
                if url not in t['urls']:
                    if len(t['urls'])>=8:raise ValueError('每个任务最多 8 个网页')
                    t['urls'].append(url)
            else:
                t=self.new_task(d,[url])
            row=read(url,snapshot=data,visited=visited)
            if row['error']:raise ValueError(row['error'])
            return self.commit_source(t,row,'本人允许本次读取浏览器快照，已保存摘录，授权结束')
    @staticmethod
    def allow_replacement(t,url,expected):
        row=next((x for x in t['sources'] if x['url']==url and not x['error']),None)
        if row:
            if url not in t.get('refreshFailures',{}) or expected!=snapshot_id(row):
                raise ValueError('已保留该网页，请直接查看原文或重新确认替换旧快照')
        elif expected is not None:raise ValueError('来源已变化，请重新核对')

    def import_copy(self,original,url,data,*,replace_snapshot=None):
        """One selected local HTML copy. Never exposed through handle() or browser RPC."""
        validate(url)
        if not url.startswith('https://') or '?' in url or url not in original['urls']:
            raise ValueError('请选择任务中不含查询参数的公开网址')
        if not isinstance(data,bytes) or not 0<len(data)<=1048576 or b'\x00' in data:
            raise ValueError('需要 1 MiB 内的静态 HTML')
        try:body=data.decode('utf-8-sig')
        except UnicodeDecodeError:raise ValueError('网页副本须为 UTF-8 编码') from None
        if not re.search(r'<(?:!doctype\s+html|html|head|body|title|p|section|div|article|h[1-6])(?:\s|>)',body,re.I):
            raise ValueError('没有识别到静态 HTML 正文')
        with self.lock:
            t=self.load(original['id'])
            if t!=original or t['phase'] in ('done','reading','writing','collecting'):
                raise ValueError('任务已变化，请重新选择')
            self.allow_replacement(t,url,replace_snapshot)
            row=read(url,snapshot=data)
            if row['error']:raise ValueError(row['error'])
            row.pop('browser',None)
            row['copySha256']=workspace.revision(data)
            return self.commit_source(t,row,'本人导入网页副本，网址未经核验，授权结束')
    def commit_source(self,t,row,event):
        if self.abort.is_set():raise ValueError('会话已结束')
        url=row['url']
        t.get('refreshFailures',{}).pop(url,None)
        t['sources']=[x for x in t['sources'] if x['url']!=url]+[row]
        t['sources'].sort(key=lambda x:t['urls'].index(x['url']))
        t['phase']='collecting' if len(t['urls'])==1 else ('review' if len(t['sources'])==len(t['urls']) else 'ready')
        self.save(t,event+' · '+url)
        return self.view(t)
    def new_task(self,d,urls):
        goal=d['goal'].strip()
        if not 1<=len(goal)<=300:raise ValueError('描述想比较的内容，最多 300 字')
        return dict(id=uuid.uuid4().hex,goal=goal,fields=terms(d['fields']),urls=urls,phase='ready',sources=[],exclude=[],log=[],files=[],notes='',refreshFailures={})
    def create(self,d):
        urls=list(dict.fromkeys(s.strip() for s in d['urls'] if s.strip()))
        if not 2<=len(urls)<=8:raise ValueError('请提供 2–8 个不同的来源')
        for url in urls:validate(url)
        t=self.new_task(d,urls)
        if 'notes' in d:
            if type(d['notes']) is not str or len(d['notes'])>8000:raise ValueError('个人结论最多 8000 字')
            t['notes']=d['notes']
        self.save(t,'创建任务，未授权读取或写入')
        return t
    def worker(self,key,token,urls,override=False):
        start=time.monotonic()
        try:
            for index,url in enumerate(urls):
                with self.lock:
                    if self.abort.is_set() or self.active.get(key)!=token:return
                    t=self.load(key)
                    if not override:
                        elapsed=(time.monotonic()-start)/index if index else None
                        note=power_tasks.advice('web',len(urls)-index,seconds=elapsed)
                        if note:
                            t['phase']='paused'
                            self.save(t,note+' 已保留读取进度，本次许可已结束。')
                            return
                    t['readingUrl']=url
                    self.save(t,'请求读取 '+url)
                result=read(url)
                with self.lock:
                    if self.abort.is_set() or self.active.get(key)!=token:return
                    t=self.load(key)
                    t.pop('readingUrl',None)
                    if result['error'] and any(x['url']==url and not x['error'] for x in t['sources']):
                        t['refreshFailures'][url]=dict(time=now(),error=result['error'],retryable=result.get('retryable',False))
                        self.save(t,'更新失败，保留原文 · '+url)
                    else:
                        t['refreshFailures'].pop(url,None)
                        t['sources']=[x for x in t['sources'] if x['url']!=url]+[result]
                        t['sources'].sort(key=lambda x:t['urls'].index(x['url']))
                        self.save(t,(result['error'] or '已读取')+' · '+url)
            with self.lock:
                if self.active.get(key)!=token or self.abort.is_set():return
                t=self.load(key)
                t['phase']='review'
                self.save(t,'读取许可已结束，等待本人核对')
        finally:
            with self.lock:
                if self.active.get(key)==token:self.active.pop(key)
    def handle(self,d):
        op=d['action']
        with self.lock:
            if op=='guide':return GUIDE
            if op=='list':
                history=[]
                for path in sorted(self.folder.glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True):
                    try:t=self.load(path.stem)
                    except (ValueError,OSError):continue
                    history.append(dict(id=t['id'],goal=t['goal'],phase=t['phase'],files=t['files'][-1:],fields=t['fields'],revision=len(t['log']),count=len(t['urls'])))
                return history
            if self.abort.is_set():raise ValueError('会话已结束')
            if op=='phone-available':return compare_plan.available()
            if op=='phone-list':return compare_plan.candidates()
            if op=='phone-preview':return compare_plan.inspect(d['name'],validate)
            if op=='phone-import':return compare_plan.resume(self,d,validate)
            if op=='create':return self.view(self.create(d))
            key=d['id']
            t=self.load(key)
            if op=='get':return self.view(t)
            if op in ('source','choose'):
                index=d['index']
                if type(index) is not int or not 0<=index<len(t['sources']):
                    raise ValueError('无效的来源编号')
                row=t['sources'][index]
                if op=='source':
                    result=dict(row,snapshot=snapshot_id(row))
                    failure=t['refreshFailures'].get(row['url'])
                    if failure:result['refreshFailure']=failure
                    return result
                if t['phase']!='review' or row['error'] or row['url'] in t['exclude']:
                    raise ValueError('请在核对阶段选择可用的来源')
                if d.get('snapshot')!=snapshot_id(row):
                    raise ValueError('原文或选择已变化，请重新查看该页')
                term=d.get('field')
                if term not in t['fields']:raise ValueError('比较项已变化，请重新核对')
                options=matches(row,term)
                line=d.get('line')
                if not options or not (line=='auto' or type(line) is int and line in [0,*options]):
                    raise ValueError('请使用匹配的原文行号、0（未找到）或 auto（撤回选择）')
                picks=row.setdefault('picks',{})
                if line=='auto':
                    picks.pop(term,None)
                    if not picks:row.pop('picks')
                    label='撤回选择'
                else:
                    picks[term]=line
                    label='采用第 '+str(line)+' 行' if line else '标为未找到'
                self.save(t,'第 '+str(index+1)+' 页 · '+term+' · '+label)
                return self.view(t)
            if t['phase']=='collecting' and op!='add':raise ValueError('请先补充第二个来源')
            if op in ('pause','stop','deny'):
                if t['phase'] in ('done','writing'):raise ValueError('已有成果，请先核对')
                self.active.pop(key,None)
                interrupt_refresh(t)
                t['phase']={'pause':'paused','stop':'stopped','deny':'denied'}[op]
                self.save(t,{'pause':'已暂停','stop':'已停止','deny':'本人拒绝授权'}[op]+'，保留已完成部分，不再发起请求')
            elif t['phase']=='reading':raise ValueError('请先暂停当前读取')
            elif op=='review' and t['phase']!='done' and len(t['sources'])==len(t['urls']):
                t['phase']='review'
                self.save(t,'恢复核对')
            elif op=='begin':
                if t['phase']=='done':raise ValueError('已有成果，请先核对')
                if d.get('allow') is not True:raise ValueError('需要本次读取许可')
                if d.get('urls')!=t['urls']:raise ValueError('材料有变化，请重新确认')
                urls=[u for u in t['urls'] if not any(s['url']==u for s in t['sources'])]
                if 'retryFailed' in d:
                    batch=retry_pages(t)
                    if urls or d.get('retry') is not None or not batch or d['retryFailed']!=batch or d.get('revision')!=len(t['log']):
                        raise ValueError('要重试的页面已变化或还有未读页面，请重新核对')
                    urls=batch
                elif d.get('retry') is not None:
                    if d['retry'] not in t['urls'] or urls:raise ValueError('请先确认未读取的来源')
                    urls=[d['retry']]
                if not urls:raise ValueError('没有新的来源，请逐项重试或另开任务')
                note=power_tasks.advice('web',len(urls))
                override=bool(note) and d.get('low') is True
                if note and not override:
                    raise ValueError(note+' 任务已保存。')
                token=uuid.uuid4().hex
                t['phase']='reading'
                self.save(t,'本次只读授权 · '+str(len(urls))+' 页')
                self.active[key]=token
                threading.Thread(target=self.worker,args=(key,token,urls,override),daemon=True).start()
            elif op=='edit':
                if t['phase']=='done':raise ValueError('请先选择另存一份')
                fields=terms(d['fields'])
                if len(d['notes'])>8000:raise ValueError('个人结论最多 8000 字')
                if any(x not in t['urls'] for x in d['exclude']):raise ValueError('未知来源')
                if 'draftName' in d:
                    name=d['draftName']
                    if not isinstance(name,str) or len(name)>103 or re.search(r'[\\/\x00-\x1f\x7f]',name):
                        raise ValueError('草稿文件名最多 103 个字符，请勿包含路径')
                    t['draftName']=name
                for row in t['sources']:
                    if 'picks' in row:
                        row['picks']={k:v for k,v in row['picks'].items() if k in fields}
                        if not row['picks']:row.pop('picks')
                t.update(fields=fields,notes=d['notes'],exclude=d['exclude'])
                self.save(t,'更新本地草稿，排除 '+str(len(t['exclude']))+' 页')
            elif op=='drop-pending':
                if d.get('urls')!=t['urls'] or t['phase'] not in ('ready','denied','paused','stopped'):
                    raise ValueError('请重新核对待确认的来源')
                kept=[x['url'] for x in t['sources']]
                if not kept or len(kept)>=len(t['urls']):raise ValueError('没有可撤回的来源')
                t['urls']=kept
                t['exclude']=[u for u in t['exclude'] if u in kept]
                t['phase']='collecting' if len(kept)==1 else 'review'
                self.save(t,'撤回未读取的网址，保留已取得的材料')
            elif op=='add':
                if 'revision' in d and d['revision']!=len(t['log']):raise ValueError('任务已变化，请重新选择')
                url=d['url'].strip()
                validate(url)
                if url in t['urls'] or len(t['urls'])>=8 or t['phase']=='done':raise ValueError('请选择新的来源，最多 8 页')
                t['urls'].append(url)
                t['phase']='ready'
                self.save(t,'新增待确认来源，未发起请求')
            elif op=='again':
                if t['phase']!='done' or d.get('copy') is not True:raise ValueError('请先核对已有成果')
                t['phase']='review'
                self.save(t,'保留原件，准备另存副本')
            elif op=='write':
                if t['phase']!='review' or d.get('allow') is not True:raise ValueError('尚未核对或已写入，请查看成果')
                name=d['name'].strip()
                if not re.fullmatch(r'[^\\/\x00-\x1f]{1,100}\.md',name) or name.startswith('.'):raise ValueError('请填写工作目录内的 .md 文件名')
                p=workspace.ROOT/name
                if os.path.lexists(p):raise ValueError('同名文件已存在，请换个文件名另存')
                data=render(t)
                t['pending']=dict(path=name,sha=workspace.revision(data))
                t['phase']='writing'
                self.save(t,'本人允许新建 '+name)
                workspace.atomic(p,data,'')
                t=self.load(key)
                if t['phase']!='done':raise ValueError('读回校验失败，请重新核对')
            else:raise ValueError('不支持的任务操作')
            return self.view(t)
