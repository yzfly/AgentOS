"""Provision shared, version-pinned interactive tools before the login broker starts."""
from pathlib import Path
import hashlib,os,subprocess,tempfile,tarfile
BASE=Path('/opt/agentos')
OMZ=Path('/usr/local/share/oh-my-zsh')
def checked(name,digest):
    path=BASE/name
    if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:raise ValueError(name)
    return path

def provision():
    if not os.access('/bin/zsh',os.X_OK):
        package=checked('zsh-5.9-r6.apk','d878d4a0116c83586a7787022320de1688b703d61d89505745e10fb917ddb44a')
        subprocess.run(['apk','add','--no-network','--repositories-file','/dev/null','--no-progress',package],check=True)
    if not OMZ.exists():
        src=checked('oh-my-zsh.tar.gz','5a5747c3e8ac8145d9a11f913899e8fd7e22b34e7c47f7faf55c83e312c16656')
        with tempfile.TemporaryDirectory(dir=OMZ.parent) as tmp:
            with tarfile.open(src) as archive:
                archive.extractall(tmp,filter='data')
            root=Path(tmp)/'ohmyzsh-4f609c7c463d944971b384cae7d4d3d199bbf907'
            if not (root/'oh-my-zsh.sh').is_file():raise ValueError('missing oh-my-zsh.sh')
            root.chmod(0o755)
            root.rename(OMZ)
    # Only migrate accounts created by the previous desktop. Leave system accounts intact.
    db=Path('/etc/passwd')
    raw=db.read_bytes()
    rows=raw.splitlines(keepends=True)
    for i,row in enumerate(rows):
        fields=row.rstrip(b'\n').split(b':')
        if (len(fields)==7 and fields[-1]==b'/bin/bash' and fields[-2]==b'/home/'+fields[0]
                and 1000<=int(fields[2])<60000):
            rows[i]=b':'.join(fields[:-1])+b':/bin/zsh\n'
    if raw!=b''.join(rows):
        with tempfile.NamedTemporaryFile(dir='/etc',delete=False) as f:
            f.writelines(rows)
            f.flush()
            os.fchmod(f.fileno(),db.stat().st_mode&0o777)
            os.fsync(f.fileno())
        os.replace(f.name,db)
    print('AgentOS | shell ready zsh + oh-my-zsh',flush=True)

if __name__=='__main__':
    os.umask(0o022)
    provision()
