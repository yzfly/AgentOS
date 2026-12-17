"""Expose a bounded snapshot to QEMU for this session. Never mount the source folder."""
import hashlib,os,re,stat,subprocess,sys,tempfile
from pathlib import Path
LIMIT=32*1024*1024+16384

def send(account,path,mode,kind):
    if not re.fullmatch('[a-z][a-z0-9_-]{0,23}',account) or mode not in ('desktop','--headless'):
        raise ValueError('请指定 AgentOS 中已经创建的登录用户名。')
    plan=kind=='--compare'
    if kind not in ('--compare','--receipts'):raise ValueError('请选择比较草稿或票据。')
    valid=path.endswith('.agentos-compare.json') if plan else path.lower().endswith('.agentos.zip')
    if not valid:
        raise ValueError('请选择 .agentos-compare.json 比较草稿。' if plan else '请选择 .agentos.zip 票据包。')
    limit=65536 if plan else LIMIT
    with os.fdopen(os.open(path,os.O_NOFOLLOW|os.O_RDONLY|os.O_NONBLOCK),'rb') as src:
        before=os.fstat(src.fileno())
        if not stat.S_ISREG(before.st_mode) or not 2<=before.st_size<=limit:
            raise ValueError('请选择大小合规的普通文件。')
        if plan and (before.st_uid!=os.getuid() or before.st_nlink!=1):
            raise ValueError('仅支持本人文件，不接受链接。')
        data=src.read(limit+1)
        if len(data)!=before.st_size or os.fstat(src.fileno()).st_ctime_ns!=before.st_ctime_ns:
            raise ValueError('源文件已变化，请重新选择。')
    if not plan and (not data.startswith(b'PK\x03\x04') or data[-22:-18]!=b'PK\x05\x06'):
        raise ValueError('票据包不完整。')
    if plan and not data.lstrip().startswith(b'{'):raise ValueError('请选择手机导出的 JSON 草稿。')
    return launch(account,data,mode,plan)

def launch(account,data,mode,plan):
    os.umask(0o077)
    mem=Path('/dev/shm')
    if not mem.is_dir():raise ValueError('本机缺少 /dev/shm 临时内存空间。')
    with tempfile.TemporaryDirectory(prefix='agentos-',dir=mem) as tmp:
        p=Path(tmp)
        (p/'ticket').write_bytes(data)
        (p/'recipient').write_text(account+' '+hashlib.sha256(data).hexdigest()+(' compare' if plan else ''),encoding='ascii')
        if plan:
            print('本次启动已指定接收账户 '+account+'。请用此账户登录。',flush=True)
            if mode=='--headless':print('agentos compare import @phone',flush=True)
            else:print('点「查看手机草稿」，或说「继续手机上的网页比较」。',flush=True)
        else:print('本次启动仅向账户 '+account+' 传递一份票据包。登录后打开「整理票据」或运行 agentos receipt-import @phone。',flush=True)
        args=['bash','compute/run.sh']
        if mode=='--headless':args.append('--console')
        args+=['-virtfs','local,path='+tmp+',mount_tag=AgentPhone,security_model=none,readonly=on']
        return subprocess.call(args)

if __name__=='__main__':
    try:sys.exit(send(*sys.argv[1:]))
    except (OSError,ValueError) as exc:
        print('AgentOS · 传递未完成。',str(exc) if isinstance(exc,ValueError) else exc.strerror,file=sys.stderr)
        sys.exit(1)
