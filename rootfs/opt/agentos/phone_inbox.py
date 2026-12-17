"""Stage one opaque, size-limited file in RAM before login. No ZIP or image decoder runs as root."""
from pathlib import Path
import hashlib,os,pwd,re,stat

LIMIT=32*1024*1024+16384

def read(folder,name,limit):
    with os.fdopen(os.open(folder/name,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW),'rb') as f:
        info=os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=limit:raise ValueError()
        data=f.read(limit+1)
        if len(data)!=info.st_size:raise ValueError()
        return data

def stage(source,dest):
    meta=read(source,'recipient',100)
    match=re.fullmatch(rb'([a-z][a-z0-9_-]{0,23}) ([0-9a-f]{64})( compare)?',meta)
    if not match:raise ValueError()
    name=match[1].decode('ascii')
    user=pwd.getpwnam(name)
    if not 1000<=user.pw_uid<60000 or user.pw_dir!='/home/'+name or user.pw_shell not in ('/bin/zsh','/bin/bash'):
        raise ValueError()
    plan=bool(match[3])
    blob=read(source,'ticket',65536 if plan else LIMIT)
    if hashlib.sha256(blob).hexdigest().encode()!=match[2]:raise ValueError()
    dest.mkdir(mode=0o700)
    target=dest/(str(user.pw_uid)+('.compare' if plan else ''))
    with target.open('xb') as out:
        out.write(blob)
        out.flush()
        os.fchmod(out.fileno(),0o400)
        os.fchown(out.fileno(),user.pw_uid,-1)
    dest.chmod(0o711)

if __name__=='__main__':
    try:
        stage(Path('/run/agentos/transfer/source'),Path('/run/agentos/phone'))
        print('AgentOS | private phone inbox ready')
    except (OSError,ValueError,KeyError):
        print('AgentOS | 未接收手机文件，请检查用户名及文件。')
        raise SystemExit(1)
