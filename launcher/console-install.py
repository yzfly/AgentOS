"""Install only the pinned ISO to a new, private virtual disk. No block device access."""
from pathlib import Path
import os,sys,shutil,hashlib,subprocess as sp,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from install_storage import header,layout,MIB,EFI_START,EFI_BYTES

def install():
    os.umask(0o077)
    os.environ.update(PATH=os.environ.get('PATH','')+':/usr/sbin:/sbin',LC_ALL='C')
    target=Path(os.environ['AGENTOS_IMAGE'])
    image=Path(os.environ['AGENTOS_ISO'])
    if not target.is_absolute() or os.path.lexists(target):raise ValueError('目标已存在或路径异常，未安装')
    folder=target.parent
    if not folder.is_dir() or folder.is_symlink() or folder.stat().st_uid!=os.getuid() or folder.stat().st_mode&0o077:
        raise ValueError('请使用当前账户的私有目录')
    for tool in ('xorriso','unsquashfs','qemu-img','resize2fs','e2fsck'):
        if not shutil.which(tool):raise ValueError('缺少命令 '+tool)
    if shutil.disk_usage(folder).free<8*1024*MIB:raise ValueError('安装需至少 8 GiB 临时空间')
    def run(*args):
        sp.run(args,check=True,stdin=sp.DEVNULL,stdout=sp.DEVNULL)
    with tempfile.TemporaryDirectory(dir=folder,prefix='.console-') as tmp:
        work=Path(tmp)
        sfs=work/'root.sfs'
        print('AgentOS | stage unpack',file=sys.stderr,flush=True)
        run('xorriso','-osirrox','on','-indev',image,'-extract','/agentos.sfs',sfs)
        sha=hashlib.sha256()
        output=work/'fresh'
        boot,system,efi=[work/k for k in ('boot','root','efi')]
        esp=layout(16*1024*MIB,True)
        with sp.Popen(['unsquashfs','-cat','-processors','2',sfs,'system.raw'],stdout=sp.PIPE) as proc:
            try:
                for name,count in [(boot,1),(system,EFI_START//MIB-1),(efi,EFI_BYTES//MIB)]:
                    with name.open('xb') as part:
                        for _ in range(count):
                            block=proc.stdout.read(MIB)
                            if len(block)!=MIB:raise ValueError('系统载荷不完整')
                            sha.update(block)
                            if block.count(0)==MIB:part.seek(MIB,1)
                            else:part.write(block)
                        part.truncate()
                if proc.stdout.read(1) or proc.wait()!=0:raise ValueError('载荷尺寸不符')
            except BaseException:
                proc.kill()
                raise
        if sha.hexdigest()!='fea760dfd5bbd3f9994a6f0e1e8cb9871fa83decc6410427da0a9cea76d1fb93':raise ValueError('系统载荷校验失败')
        with boot.open('r+b') as f:
            data=header(f.read(512),esp)
            f.seek(0)
            f.write(data)
        print('AgentOS | stage disk',file=sys.stderr,flush=True)
        run('e2fsck','-fn',system)
        # resize2fs requires an up-to-date last-check stamp. Only the verified
        # throwaway partition is writable, never the ISO or an existing user disk.
        run('e2fsck','-fp',system)
        os.truncate(system,esp-MIB)
        run('resize2fs',system)
        run('e2fsck','-fn',system)
        run('qemu-img','convert','-f','raw','-O','qcow2',boot,system,efi,output)
        print('AgentOS | stage check',file=sys.stderr,flush=True)
        run('qemu-img','check','-f','qcow2',output)
        output.chmod(0o600)
        with output.open('rb') as f:os.fsync(f.fileno())
        os.link(output,target)
        fd=os.open(folder,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
    print('AgentOS | installed 16 GiB. Run ./agentos --headless for console login.')

if __name__=='__main__':
    try:install()
    except (OSError,ValueError,sp.CalledProcessError) as exc:sys.exit('AgentOS · '+str(exc))
