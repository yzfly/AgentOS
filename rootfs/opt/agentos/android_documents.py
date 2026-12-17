"""Hand a single reviewed workspace snapshot to the pinned Android reader."""
import base64,hashlib,os,re,secrets,stat
from pathlib import Path

PACKAGE='com.yzfly.lightread.debug'
DIGEST='4b615d06dcb26a687795ee442e583376d0564cb5b783b13b6bef26f04d0ce1ad'
BYTES=20909082
VERSION='2.16.0'
PROVIDER='io.agentos.documents'
LIMIT=16*1024*1024
TYPES={'.txt':'text/plain','.epub':'application/epub+zip','.pdf':'application/pdf'}

def validate(path):
    if (not isinstance(path,str) or not path.isprintable() or path!=path.strip() or
        len(path.encode())>1024 or '\\' in path or any(not v or v.startswith('.') or v!=v.strip() for v in path.split('/'))):
        raise ValueError('请选择工作文件中的相对路径')
    if Path(path).suffix.lower() not in TYPES or len(Path(path).name.encode())>180:
        raise ValueError('轻阅支持 TXT、EPUB 和 PDF，请检查文件名')

def snapshot(path):
    import workspace
    validate(path)
    folder=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    try:
        fd=os.open(workspace.ROOT,folder)
        try:
            *parts,name=path.split('/')
            for part in parts:
                child=os.open(part,folder,dir_fd=fd)
                os.close(fd)
                fd=child
            with os.fdopen(os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd),'rb') as src:
                info=os.fstat(src.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or not 0<info.st_size<=LIMIT:
                    raise ValueError('请选择 16 MiB 以内的非空普通文档')
                data=src.read(LIMIT+1)
                if len(data)!=info.st_size or os.fstat(src.fileno()).st_mtime_ns!=info.st_mtime_ns:
                    raise ValueError('文档已变化，请重新确认')
        finally:os.close(fd)
    except OSError:raise ValueError('无法打开工作文件，请检查路径和文件权限') from None
    ext=Path(name).suffix.lower()
    if ext=='.txt':
        try:data.decode('utf-8-sig')
        except UnicodeError:raise ValueError('请先把文本转换成 UTF-8') from None
        if b'\x00' in data:raise ValueError('请选择纯文本文档')
    if (ext=='.pdf' and not data.startswith(b'%PDF-')) or (ext=='.epub' and not data.startswith(b'PK\x03\x04')):
        raise ValueError('文档内容与扩展名不符')
    return dict(path=path,size=len(data),sha256=hashlib.sha256(data).hexdigest()),data

def validate_build(file):
    p=Path(file)
    if not p.is_file() or p.stat().st_size!=BYTES or hashlib.sha256(p.read_bytes()).hexdigest()!=DIGEST:
        raise ValueError('轻阅安装包与已核验的版本不一致')

def prepare(rt,key,path,approved):
    record,data=snapshot(path)
    if not approved or approved!=record['sha256']:raise ValueError('文件已变化，请重新确认')
    user=rt.targets[key]
    rt.check()
    info=rt.package_info(PROVIDER,user)
    if not info or info[1]!=rt.documents:raise ValueError('文件传送组件已变化，请重新启动')
    name=Path(path).name
    ext=Path(name).suffix.lower()
    label=base64.urlsafe_b64encode((Path(name).stem+ext).encode()).decode().rstrip('=')
    uri='content://'+PROVIDER+'/'+secrets.token_hex(24)+'/'+label
    def exchange(op,data=None):
        return rt.adb('shell','-T','content',op,'--user',str(user),'--uri',uri,data=data)
    result=exchange('write',data)
    if result.returncode or result.stderr.strip() or result.stdout.strip():
        raise ValueError('轻阅未收到文档，请检查运行环境')
    verify=exchange('read')
    if verify.returncode or verify.stdout!=data:raise ValueError('文档传输校验失败，请重新尝试')
    return uri,TYPES[ext]
