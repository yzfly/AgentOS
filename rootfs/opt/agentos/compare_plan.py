"""An untrusted phone draft carries data only. Network and write grants stay local."""
import json
import os
import re
import stat
from urllib.parse import urlsplit

import workspace

SUFFIX='.agentos-compare.json'
LIMIT=65536
INBOX='/run/agentos/phone'
SESSION='@phone'

def staged_file():
    return str(os.getuid())+'.compare'

def staged_identity(s):
    if stat.S_IMODE(s.st_mode)!=0o400:
        raise ValueError('本次启动的草稿权限异常，请重新传入')
    return identity(s)

def available():
    # Login may show an invitation, never the contents or the host file name.
    try:
        staged_identity(os.stat(os.path.join(INBOX,staged_file()),follow_symlinks=False))
        return True
    except (OSError,ValueError):
        return False


def valid_name(s):
    return (isinstance(s,str) and s.endswith(SUFFIX) and not s.startswith('.') and
            s.isprintable() and '/' not in s and '\\' not in s and len(s.encode())<=255)

def identity(s):
    if (not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_nlink!=1 or
            not 0<s.st_size<=LIMIT):
        raise ValueError('仅接收本人不超过 64 KiB 的普通草稿文件，不接受链接')
    return s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns

def candidates():
    names=[]
    with os.scandir(workspace.ROOT) as entries:
        for entry in entries:
            if not valid_name(entry.name):continue
            try:identity(entry.stat(follow_symlinks=False))
            except (OSError,ValueError):continue
            names.append(entry.name)
    return ([SESSION] if available() else [])+sorted(names,reverse=True)

def pairs(items):
    obj=dict(items)
    if len(items)!=len(obj):raise ValueError('草稿中有重复的字段')
    return obj

def parse(raw,validate):
    def text(s,limit,multiline=False):
        return (type(s) is str and len(s)<=limit and (multiline or (s and s==s.strip())) and
                all(c.isprintable() or (multiline and c=='\n') or c=='\u3000' for c in s))
    try:p=json.loads(raw.decode('utf-8'),object_pairs_hook=pairs)
    except (ValueError,RecursionError):raise ValueError('文件损坏，请在手机上重新导出') from None
    if (type(p) is not dict or set(p)!={'format','goal','fields','urls','notes'} or
        p['format']!='agentos.compare/1' or not text(p['goal'],300) or not text(p['notes'],8000,True)):
        raise ValueError('无法识别手机比较草稿，检查格式和版本')
    for key,low,high,limit in [('fields',1,6,40),('urls',2,8,1000)]:
        vals=p[key]
        if (type(vals) is not list or not low<=len(vals)<=high or not all(text(v,limit) for v in vals)
            or len(set(vals))!=len(vals)):
            raise ValueError('需要 1–6 个比较项和 2–8 个不同的网址')
    if p['urls']!=['sample://north','sample://notice']:
        for url in p['urls']:
            validate(url)
            host=urlsplit(url).netloc.lower()
            if (not url.startswith('https://') or '?' in url or '#' in url or len(host)>253 or
                not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}',host) or
                host.endswith(('.local','.localhost','.internal','.home','.lan','.onion'))):
                raise ValueError('请仅使用不含账号、端口、参数和片段的公开 HTTPS 网址')
    return p

def inspect(name,validate):
    if name==SESSION:
        if not available():raise ValueError('本次启动没有传给当前账户的比较草稿。请在主机用 --compare 指定已有账户和草稿。')
        folder,name,check=INBOX,staged_file(),staged_identity
    else:
        if not valid_name(name):raise ValueError('请选择 ~/agent 第一层的 .agentos-compare.json 文件')
        folder,check=workspace.ROOT,identity
    # The per-boot inbox is searchable (0711), never list its other entries.
    directory=os.open(folder,os.O_DIRECTORY|os.O_PATH|os.O_NOFOLLOW)
    try:
        def current():return check(os.stat(name,dir_fd=directory,follow_symlinks=False))
        before=current()
        fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=directory)
        with os.fdopen(fd,'rb') as f:
            if check(os.fstat(fd))!=before:raise ValueError('文件已变化，请重新选择')
            raw=f.read(LIMIT+1)
            if len(raw)!=before[2] or check(os.fstat(fd))!=before or current()!=before:
                raise ValueError('文件已变化，请重新选择')
    finally:os.close(directory)
    plan=parse(raw,validate)
    return dict(plan,sha=workspace.revision(raw))

def resume(store,request,validate):
    plan=inspect(request['name'],validate)
    if request.get('allow') is not True or request.get('sha')!=plan['sha']:
        raise ValueError('请重新核对这份草稿，未取得接续许可')
    # A second import should reopen the local task, even after edits or a restart.
    key=plan['sha'][:32]
    path=store.path(key)
    if os.path.lexists(path):
        if path.is_symlink():raise ValueError('本地任务路径无效')
        original=store.load(key)
        if original.get('phoneSha')!=plan['sha']:raise ValueError('任务编号冲突，未覆盖本地进度')
        return store.view(original)
    task=store.new_task(plan,plan['urls'])
    task.update(id=key,phoneSha=plan['sha'],notes=plan['notes'])
    store.save(task,'接续手机草稿，来源和判断待核对，未授权读取或写入',fresh=True)
    return store.view(task)
