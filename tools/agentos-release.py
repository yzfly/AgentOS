"""AgentOS offline release signing helper. Python 3.10+ and OpenSSH ssh-keygen."""
import argparse,base64,hashlib,os,re,stat,subprocess,sys,tempfile
from pathlib import Path
IDENTITY='agentos-release@agentos.ren'
NS='agentos-release'
def require(ok,text):
    if not ok:raise ValueError(text)
def ssh(*args,data=None,output=False):
    return subprocess.run(['ssh-keygen',*args],input=data,check=True,
        stdout=subprocess.PIPE if output else None).stdout
def regular(path):
    st=path.lstat()
    require(stat.S_ISREG(st.st_mode),'需要普通文件 '+str(path))
    return st
def small(path,limit=1024*1024):
    require(regular(path).st_size<=limit,'文件过大')
    return path.read_bytes()
def pub(file):
    parts=small(file,1024).decode().strip().split()
    require(len(parts)>=2 and parts[0]=='ssh-ed25519','需要 Ed25519 公钥')
    raw=base64.b64decode(parts[1],validate=True)
    require(len(raw)==51 and raw[:19]==bytes.fromhex('0000000b7373682d6564323535313900000020'),'公钥格式错误')
    fp='SHA256:'+base64.b64encode(hashlib.sha256(raw).digest()).decode().rstrip('=')
    return ' '.join(parts[:2]),fp
def validate_manifest(path,content,version):
    require(path.name=='SHA256SUMS','需要 SHA256SUMS')
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}',version),'版本格式错误')
    files={}
    for line in content.decode('ascii').splitlines():
        found=re.fullmatch(r'([a-f0-9]{64})  ([A-Za-z0-9][A-Za-z0-9_.+-]{0,190})',line)
        require(found is not None,'校验清单格式错误或含不安全的路径')
        value,name=found.groups()
        require(name not in files and name not in ['SHA256SUMS','SHA256SUMS.sig'],'重复或递归条目')
        files[name]=value
    expected={'AgentOS-'+version+'-'+tail for tail in ['x86_64.iso','Start.tar.gz']}
    require(expected<=files.keys(),'缺少同版 ISO 或 Start 启动包')
    for name,sha in files.items():
        f=path.parent/name
        regular(f)
        h=hashlib.sha256()
        with f.open('rb') as inp:
            for block in iter(lambda:inp.read(1024**2),b''):h.update(block)
        require(h.hexdigest()==sha,'文件校验不符 '+name)
    print('清单内文件校验通过',len(files))
def check(public,fp,sig,data):
    key,actual=pub(public)
    require(fp==actual,'公钥指纹不匹配')
    with tempfile.TemporaryDirectory() as tmp:
        allowed=Path(tmp)/'allowed'
        allowed.write_text(f'{IDENTITY} namespaces="{NS}" {key}\n')
        regular(sig)
        ssh('-Y','verify','-f',allowed,'-I',IDENTITY,'-n',NS,'-s',sig,data=data)
def run():
    os.umask(0o077)
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='command',required=True)
    for op in ('init','fingerprint','sign','verify'):
        p=sub.add_parser(op)
        p.add_argument('key',type=Path)
        if op in ('sign','verify'):
            p.add_argument('fingerprint')
            p.add_argument('version')
            p.add_argument('manifest',type=Path)
    a=parser.parse_args()
    key=a.key.expanduser()
    public=Path(str(key)+'.pub') if a.command in ('sign','init') else key
    if a.command=='init':
        key.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        require(not key.parent.is_symlink() and key.parent.stat().st_mode&0o077==0,'请使用权限 0700 的专用目录')
        require(not os.path.lexists(key) and not os.path.lexists(public),'目标密钥已存在')
        require(sys.stdin.isatty(),'请在本人离线终端操作')
        print('请设置非空口令并妥善备份。')
        ssh('-t','ed25519','-a','100','-C',IDENTITY,'-f',key)
    if a.command in ('sign','init'):
        st=regular(key)
        require(st.st_uid==os.getuid() and st.st_mode&0o077==0,'私钥必须仅本人可读写')
        unlocked=subprocess.run(['ssh-keygen','-y','-P','','-f',key],capture_output=True)
        require(unlocked.returncode!=0,'该私钥没有口令，禁止用于发行。请另建带口令的密钥。')
    if a.command in ('init','fingerprint'):
        print(pub(public)[1])
        return
    path=a.manifest
    data=small(path)
    sig=path.with_suffix('.sig')
    require(pub(public)[1]==a.fingerprint,'公钥指纹不匹配')
    if a.command=='verify':
        check(public,a.fingerprint,sig,data)
        validate_manifest(path,data,a.version)
        return
    require(not os.path.lexists(sig),'签名已存在，请勿覆盖')
    validate_manifest(path,data,a.version)
    message=ssh('-Y','sign','-f',key,'-n',NS,data=data,output=True)
    with tempfile.TemporaryDirectory() as tmp:
        temp=Path(tmp)/'check.sig'
        temp.write_bytes(message)
        check(public,a.fingerprint,temp,data)
    require(small(path)==data,'签名过程中清单发生变化')
    with sig.open('xb') as f:f.write(message)
    print('已签名并复验',sig)
if __name__=='__main__':
    try:run()
    except (OSError,ValueError,subprocess.CalledProcessError) as err:
        print('停止操作',err,file=sys.stderr)
        sys.exit(1)
