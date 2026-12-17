"""Inspect and import the specific offline ZIP format written by AgentOS Mobile."""
import io,json,os,stat,struct,threading,zipfile
import receipt_scan as scan
import reimburse as ledger
import workspace as ws

TOTAL=32*1024*1024
LOCK=threading.Lock()

def inbox():
    return '/run/agentos/phone/'+str(os.getuid())

def available():
    try:
        st=os.lstat(inbox())
        return stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and 0<st.st_size<=TOTAL+16384
    except OSError:return False

def read(path):
    if path=='@phone':
        if not available():raise ValueError('本次启动没有传给你的票据包，请检查启动选项和账户')
        with os.fdopen(os.open(inbox(),os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as src:
            data=src.read(TOTAL+16385)
            if len(data)>TOTAL+16384:raise ValueError('票据包过大')
            return data
    return ledger.read(path,extensions=('.agentos.zip',),limit=TOTAL+16384)

def parse(blob):
    # Mobile emits only STORED entries, a bounded central directory and no archive comment.
    if len(blob)<22:raise ValueError('票据包不完整')
    sig,volume,cd,entries,n,size,offset,comment=struct.unpack('<4s4H2LH',blob[-22:])
    if (sig!=b'PK\x05\x06' or volume or cd or entries!=n or not 2<=n<=scan.FILES+1 or comment
            or offset+size+22!=len(blob) or size>4096):
        raise ValueError('请选择手机导出的完整票据包，最多 12 张')
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            files=[f'{i:02d}.jpg' for i in range(1,n)]
            if z.namelist()!=files+['receipts.json']:raise ValueError('票据包文件清单不符')
            total=0
            for item in z.infolist():
                kind=stat.S_IFMT(item.external_attr>>16)
                if (item.compress_type!=zipfile.ZIP_STORED or item.compress_size!=item.file_size or
                    item.flag_bits&1 or item.orig_filename!=item.filename or kind not in (0,stat.S_IFREG)):
                    raise ValueError('不支持外部压缩包、链接或加密条目')
                if item.filename=='receipts.json':
                    if item.file_size>4096:raise ValueError('票据清单过大')
                else:
                    if not 1<=item.file_size<=scan.MAX_FILE:raise ValueError('单张票据不得超过 8 MiB')
                    total+=item.file_size
            if total>TOTAL:raise ValueError('票据合计超过 32 MiB')
            manifest=json.loads(z.read('receipts.json'))
            photos={}
            packed=[]
            for filename in files:
                data=z.read(filename)
                if not data.startswith(b'\xff\xd8\xff') or not data.endswith(b'\xff\xd9'):raise ValueError('照片格式错误或不完整')
                packed.append(dict(file=filename,sha256=ws.revision(data)))
                photos[filename]=data
            if (manifest!=dict(type='agentos.receipts',version=1,photos=packed)
                    or type(manifest['version'])!=int):
                raise ValueError('票据清单或照片校验失败，请重新从手机导出')
            for data in photos.values():scan.raster(data,False,0,None).close()
            return photos
    except (zipfile.BadZipFile,UnicodeError,json.JSONDecodeError,NotImplementedError,OSError,RecursionError,RuntimeError) as exc:
        raise ValueError('票据包损坏，请重新导出') from exc

def exists(folder,photos):
    try:os.lstat(ws.ROOT/folder)
    except FileNotFoundError:return False
    if any(scan.load(folder+'/'+name)!=data for name,data in photos.items()):
        raise ValueError('同名目录里的照片已改变，未覆盖。请先检查已有文件')
    return True

def publish(folder,photos):
    root=os.open(ws.ROOT,ledger.DIR)
    try:
        os.mkdir(folder,0o700,dir_fd=root)
        dest=os.open(folder,ledger.DIR,dir_fd=root)
        made=[]
        try:
            for name,data in photos.items():
                handle=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=dest)
                made.append(name)
                with os.fdopen(handle,'wb') as f:
                    f.write(data)
                    f.flush()
                    os.fsync(f)
            os.fsync(dest)
        except Exception:
            for name in made:os.unlink(name,dir_fd=dest)
            os.rmdir(folder,dir_fd=root)
            raise
        finally:os.close(dest)
    finally:os.close(root)

def inspect(d,save=False):
    path=d.get('path')
    blob=read(path)
    sha=ws.revision(blob)
    if save and sha!=d.get('revision'):raise ValueError('票据包已变化，请重新检查')
    photos=parse(blob)
    folder='手机票据-'+sha[:16]
    with LOCK:
        reused=exists(folder,photos)
        if save and not reused:
            if ws.revision(read(path))!=sha:raise ValueError('票据包已变化，请重新检查')
            publish(folder,photos)
    result=dict(count=len(photos),size=sum(map(len,photos.values())),folder=folder,revision=sha,reused=reused)
    if save:result['paths']=[folder+'/'+name for name in photos]
    return result

def terminal(d):
    import sys
    plan=inspect(d)
    print(json.dumps(plan,ensure_ascii=False),flush=True)
    if not d.get('save'):return 0
    if not (sys.stdin.isatty() and sys.stderr.isatty()):raise ValueError('请在交互终端确认导入')
    verb='复用' if plan['reused'] else '新建'
    print(f"{verb} ~/agent/{plan['folder']}，共 {plan['count']} 张照片。输入 IMPORT 确认 > ",end='',file=sys.stderr,flush=True)
    if sys.stdin.readline().strip()!='IMPORT':return 1
    result=inspect(dict(path=d['path'],revision=plan['revision']),True)
    print('agentos expenses '+' '.join(result['paths']))
    return 0
