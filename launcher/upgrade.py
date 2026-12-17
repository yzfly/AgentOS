"""Build a separate H4.43p2 qcow2 from a shut-down H4.43p1 virtual disk, as the owner."""
from pathlib import Path
import fcntl,hashlib,os,stat,shutil,struct,subprocess as sp,tempfile,sys
ROOT=Path(__file__).resolve().parent
M=1024*1024

def require(value,message):
    if not value:raise ValueError(message)

def digest(file):
    h=hashlib.sha256()
    with file.open('rb') as src:
        while data:=src.read(M):h.update(data)
    return h.hexdigest()

def layout(raw,size):
    with raw.open('rb') as f:
        table=f.read(512)
        f.seek(M+1024)
        sb=f.read(1024)
    part=struct.Struct('<B3xB3xII')
    root=part.unpack_from(table,446)
    efi=part.unpack_from(table,462)
    esp=efi[2]*512
    require(table[510:]==b'\x55\xaa' and not any(table[478:510]) and esp in (6144*M,size-64*M)
            and efi==(0,239,esp//512,131072) and root==(128,131,2048,esp//512-2048),
            '仅支持 H4.43p1 安装器创建的标准系统盘。')
    require(sb[56:58]==b'\x53\xef' and int.from_bytes(sb[58:60],'little')==1
            and not int.from_bytes(sb[96:100],'little')&4,'文件系统未正常关闭，请从 H4.43p1 正常关机。')
    return esp//M

def upgrade():
    os.umask(0o077)
    os.environ.update(LC_ALL='C',PATH=os.environ.get('PATH','')+':/usr/sbin:/sbin')
    folder=Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')/'AgentOS/host-0.14'
    source=folder/'installed-0.16-H4.43p1.qcow2'
    target=folder/'installed-0.16-H4.43p2.qcow2'
    require(folder.is_absolute() and ',' not in str(folder) and folder.is_dir() and not folder.is_symlink()
            and folder.stat().st_uid==os.getuid() and stat.S_IMODE(folder.stat().st_mode)==0o700,
            '请使用安装 H4.43p1 时的主机账户。')
    require(not os.path.lexists(target),'已有 H4.43p2 个人盘，请直接启动。')
    require(source.is_file() and not source.is_symlink(),'找不到独立的 H4.43p1 个人盘。')
    for tool in ('qemu-img','debugfs','dd','e2fsck','cp'):
        require(shutil.which(tool),'缺少 '+tool+'，请安装 qemu-utils、e2fsprogs 和 coreutils。')
    entries=[line.split('  ') for line in (ROOT/'H4.43p1.sha256').read_text().splitlines()]
    require(len(entries)==14 and len({Path(path).name for _,path in entries})==14,'更新文件清单无效。')
    fd=os.open(source,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as src,tempfile.TemporaryDirectory(dir=folder,prefix='.upgrade-') as tmp:
        work=Path(tmp)
        def run(*args,**kw):
            return sp.run(args,cwd=work,stdout=sp.PIPE,stderr=sp.PIPE,check=True,**kw).stdout
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid() and info.st_nlink==1,'仅支持本人的独立虚拟盘。')
        try:fcntl.lockf(src,fcntl.LOCK_NB|fcntl.LOCK_SH)
        except BlockingIOError:raise ValueError('旧盘正在使用，请先正常关机。') from None
        h=src.read(104)
        require(len(h)==104 and h[:8]==b'QFI\xfb\x00\x00\x00\x03' and not any(h[8:20]+h[32:36]+h[60:72])
                and not int.from_bytes(h[72:80],'big')&~16,'仅支持标准独立 qcow2 文件，不支持快照或外部依赖。')
        size=int.from_bytes(h[24:32],'big')
        require(6208*M<=size<=2**41 and size%M==0,'旧盘容量不符合要求。')
        require(shutil.disk_usage(folder).free>info.st_blocks*512*3+512*M,'请为升级副本预留更多空间。')
        print('正在读取 H4.43p1 个人盘，原盘保留。新盘不含 ClawVPN 核心。',flush=True)
        ref='/proc/self/fd/'+str(fd)
        # QEMU uses byte-range locks that conflict with our shared source lock.
        # Let it inspect only a private snapshot while the source stays locked.
        run('cp','--reflink=auto','--sparse=always',ref,'copy',pass_fds=(fd,))
        run('qemu-img','check','-f','qcow2','copy')
        run('qemu-img','convert','-f','qcow2','-O','raw','copy','flat')
        (work/'copy').unlink()
        esp=layout(work/'flat',size)
        for name,start,count in [('boot',0,1),('system',1,esp-1),('tail',esp,size//M-esp)]:
            run('dd','if=flat','of='+name,'bs=1M','skip='+str(start),'count='+str(count),'conv=sparse','status=none')
            require((work/name).stat().st_size==count*M,'复制分区失败。')
        (work/'flat').unlink()
        def mode(path):
            return '0755' if Path(path).name in ('agentos','session','start','boot','lightsearch','tokencode','ClawVPNCore') else '0644'
        def check(path,expected):
            item=run('debugfs','-R','stat '+path,'system')
            if expected=='-':
                require(not item,'升级目标已经存在 '+path)
                return
            require(all(s in item for s in (b'Type: regular',b'Links: 1 ',b'User:     0',b'Mode:  '+mode(path).encode())),
                    '系统文件权限异常 '+path)
            run('debugfs','-R','dump '+path+' actual','system')
            current=work/'actual'
            require(current.is_file() and digest(current)==expected,'文件不匹配 '+path+'，请检查版本和本地修改。')
            current.unlink()
        run('e2fsck','-fn','system')
        print('正在检查系统版本和文件…',flush=True)
        for old,path in entries:check(path,old)
        for old,path in entries:
            payload=ROOT/'guest'/Path(path).name
            shutil.copyfile(payload,work/'payload')
            if old!='-':run('debugfs','-w','-R','rm '+path,'system')
            for cmd in ('write payload '+path,'set_inode_field '+path+' mode 010'+mode(path),
                        'set_inode_field '+path+' uid 0','set_inode_field '+path+' gid 0'):
                run('debugfs','-w','-R',cmd,'system')
            check(path,digest(payload))
        run('e2fsck','-fn','system')
        print('正在生成 H4.43p2 个人盘…',flush=True)
        run('qemu-img','convert','-f','raw','-O','qcow2','boot','system','tail','new')
        run('qemu-img','check','-f','qcow2','new')
        out=work/'new'
        out.chmod(0o600)
        with out.open('rb') as f:os.fsync(f)
        latest=source.lstat()
        require((info.st_dev,info.st_ino,info.st_mtime_ns,info.st_size)==
                (latest.st_dev,latest.st_ino,latest.st_mtime_ns,latest.st_size),'原盘有变动，已取消。')
        os.link(out,target)
        directory=os.open(folder,os.O_DIRECTORY|os.O_RDONLY)
        try:os.fsync(directory)
        finally:os.close(directory)
        print('H4.43p2 已准备好。运行 ./agentos 即可启动。可用旧版启动包打开原有 H4.43p1 个人盘。')

if __name__=='__main__':
    try:upgrade()
    except sp.CalledProcessError as e:sys.exit('AgentOS · '+e.cmd[0]+' 检查失败，旧盘已保留。')
    except (OSError,ValueError) as e:sys.exit('AgentOS · '+str(e))
