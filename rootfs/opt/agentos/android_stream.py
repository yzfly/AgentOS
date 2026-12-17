"""Single outstanding frame, lossless RGBA at source resolution. Dedicated Android 12 only."""
import os,re,select,struct,subprocess,time,zlib
import array,fcntl,mmap,secrets,socket,stat

MAX_BYTES=4194304*4
# Linux F_SEAL_FUTURE_WRITE is missing from some Python versions.
SEALS=fcntl.F_SEAL_SEAL|fcntl.F_SEAL_SHRINK|fcntl.F_SEAL_GROW|getattr(fcntl,'F_SEAL_FUTURE_WRITE',16)

def receive_buffer(peer,client,server):
    _,uid,_=struct.unpack('3i',peer.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
    if uid not in (0,2000):raise PermissionError('Android 显示进程身份不符')
    auth=bytearray()
    while len(auth)<32:
        part=peer.recv(32-len(auth))
        if not part:raise PermissionError('Android 显示连接已关闭')
        auth.extend(part)
    if not secrets.compare_digest(auth,client):raise PermissionError('Android 显示通道不符')
    peer.sendall(server)
    # Python 3.11 recv_fds does not forward MSG_CMSG_CLOEXEC to recvmsg.
    fds=array.array('i')
    data,ancillary,flags,_=peer.recvmsg(1,socket.CMSG_SPACE(2*fds.itemsize),socket.MSG_CMSG_CLOEXEC)
    try:
        for level,kind,payload in ancillary:
            if level==socket.SOL_SOCKET and kind==socket.SCM_RIGHTS:
                fds.frombytes(payload[:len(payload)-len(payload)%fds.itemsize])
        if data!=b'\x01' or len(fds)!=1 or flags&socket.MSG_CTRUNC:
            raise ValueError('Android 显示缓冲区数量无效')
        fd=fds[0]
        info=os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_size!=MAX_BYTES or info.st_nlink
                or fcntl.fcntl(fd,fcntl.F_GET_SEALS)&SEALS!=SEALS):
            raise ValueError('Android 显示缓冲区不可用')
        return mmap.mmap(fd,MAX_BYTES,access=mmap.ACCESS_READ)
    finally:
        for fd in fds:os.close(fd)


def location(digest):
    if not isinstance(digest,str) or not re.fullmatch('[0-9a-f]{64}',digest):
        raise ValueError('Android 显示组件摘要无效')
    return '/data/local/tmp/agentos-'+digest+'.dex'

def unpack(data,size):
    dec=zlib.decompressobj()
    pixels=dec.decompress(data,size+1)
    if len(pixels)!=size or not dec.eof or dec.unused_data or dec.unconsumed_tail:
        raise ValueError('Android 画面解码失败')
    return pixels

class Stream:
    def __init__(self,app,digest):
        path=location(digest)
        if app._adb('shell','sha256sum',path).split()[:1]!=[digest.encode()]:
            raise ValueError('Android 显示组件已改变，请重新启用')
        if not re.fullmatch(r'[a-zA-Z]\w*(?:\.[a-zA-Z]\w*)+',app.package,re.ASCII):
            raise ValueError('Android 包名无效')
        app.authorize()
        self.process=subprocess.Popen(['adb','-s',app.serial,'shell','-T','CLASSPATH='+path,
            'app_process','/','io.agentos.stream.Frames',app.package,str(app.user)],
            bufsize=0,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        self.reset_stream()
        folder=os.getenv('AGENTOS_FRAME_DIR')
        if folder:
            try:self.connect_local(folder)
            except Exception:
                self.close()
                raise

    def reset_stream(self):
        self.cached=None
        self.transferred=0
        self.unchanged=0
        self.hints=True
        self.still=False
        self.skipped=0
        self.last_skipped=False
        self.shared=None
        self.controls=None
        self.direct=False

    def connect_local(self,folder):
        if not re.fullmatch('/dev/shm/agentos-[a-zA-Z0-9]{8}/frames',folder) or os.path.realpath(folder)!=folder:
            raise PermissionError('需要独立的 Android 显示目录')
        for path,mode in [(os.path.dirname(folder),0o700),(folder,0o711)]:
            info=os.stat(path)
            if info.st_uid!=os.getuid() or info.st_mode!=stat.S_IFDIR|mode:
                raise PermissionError('Android 显示目录权限错误')
        name=secrets.token_hex(16)
        path=os.path.join(folder,name)
        client,server=secrets.token_bytes(32),secrets.token_bytes(32)
        with socket.socket(socket.AF_UNIX) as listener:
            listener.bind(path)
            try:
                os.chmod(path,0o622)
                listener.listen(1)
                listener.settimeout(5)
                if self.process.stdin.write(b'I'+name.encode()+client+server)!=97:
                    raise ValueError('Android 显示连接已中断')
                with listener.accept()[0] as peer:
                    peer.settimeout(4)
                    self.shared=receive_buffer(peer,client,server)
                    self.controls=peer.dup()
                if self.read(4,time.monotonic()+4)!=struct.pack('>i',1):
                    raise ValueError('Android 显示通道确认失败')
            finally:os.unlink(path)

    def close(self):
        if self.controls is not None:
            self.controls.close()
            self.controls=None
        if self.shared is not None:
            self.shared.close()
            self.shared=None
        p=self.process
        p.stdin.close()
        p.stdout.close()
        try:p.wait(timeout=1)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
        self.cached=None

    def read(self,size,end):
        fd=self.process.stdout.fileno()
        buf=bytearray()
        while len(buf)<size:
            remaining=end-time.monotonic()
            if remaining<=0 or not select.select([fd],[],[],remaining)[0]:
                raise TimeoutError('Android 画面传输超时')
            data=os.read(fd,min(size-len(buf),262144))
            if not data:raise ValueError('Android 画面连接已中断')
            buf.extend(data)
        self.transferred+=len(buf)
        return buf

    def _command(self,packet):
        if self.controls is not None:self.controls.sendall(packet)
        elif self.process.stdin.write(packet)!=len(packet):raise ValueError('Android 连接已中断')

    def _reply(self,size,end):
        if self.controls is None:return self.read(size,end)
        result=bytearray()
        while len(result)<size:
            remaining=end-time.monotonic()
            if remaining<=0 or not select.select([self.controls],[],[],remaining)[0]:
                raise TimeoutError('Android 输入超时')
            chunk=self.controls.recv(size-len(result))
            if not chunk:raise PermissionError('Android 输入连接已关闭')
            result.extend(chunk)
        return result

    def users(self):
        end=time.monotonic()+4
        self._command(b'U')
        result=[]
        for _ in range(3):
            length,=struct.unpack('>i',self._reply(4,end))
            if not 0<length<=131072:raise ValueError('无法核对 Android 资料')
            result.append(self._reply(length,end).decode('utf-8'))
        return result

    def tap(self,x,y):
        self.motion('tap',x,y)

    def motion(self,action,x,y,*steps):
        code={'tap':b'T','down':b'D','move':b'M','up':b'E','cancel':b'C','wheel':b'W'}.get(action)
        if (not code or len(steps)!=(2 if action=='wheel' else 0)
                or any(type(d)!=int or abs(d)>8000 for d in steps)
                or (steps and not any(steps))):
            raise ValueError('无效的 Android 指针事件')
        packet=struct.pack('>ciiii' if steps else '>cii',code,x,y,*steps)
        end=time.monotonic()+4
        self._command(packet)
        if self._reply(4,end)!=b'\x00\x00\x00\x01':raise PermissionError('当前窗口不属于获准应用，已暂停输入')

    def next(self,profile=None):
        if profile is None:
            # Continuous changes keep the full-speed path. Consult the compositor
            # only after an actual repeated frame on a verified local connection.
            hint=getattr(self,'hints',False) and self.still and self.direct and self.shared is not None
            return self._frame(b'H' if hint else b'F')
        started=time.monotonic_ns()
        pic=self._frame(b'P')
        ready=time.monotonic_ns()
        times=struct.unpack('>5Q',self.read(40,time.monotonic()+4))
        profile.append((*times,ready-started-sum(times),ready-started))
        return pic

    def _frame(self,request):
        from gi.repository import GdkPixbuf,GLib
        end=time.monotonic()+getattr(self,"frame_timeout",8)
        if self.process.stdin.write(request)!=1:raise ValueError('Android 连接已中断')
        n,=struct.unpack('>i',self.read(4,end))
        shared=n in (-2,-3) and getattr(self,'shared',None) is not None
        self.last_skipped=False
        if n==-4 and request==b'H' and self.shared is not None and self.cached is not None and self.direct:
            self.unchanged+=1
            self.skipped+=1
            self.last_skipped=True
            return self.cached
        if shared:self.direct=n==-3
        if n>0 and getattr(self,'shared',None) is not None:raise ValueError('Android 显示模式不一致')
        if n==-6:raise ValueError('受保护的应用画面不能显示')
        if n==-5:raise ValueError('Android 尚未提交画面')
        if n<0 and not shared:raise PermissionError('当前窗口不属于获准应用，已暂停显示和输入')
        self.still=n==0
        if not n and self.cached is not None:
            self.unchanged+=1
            return self.cached
        if not shared and not 0<n<=17000000:raise ValueError('无效的 Android 画面')
        w,h=struct.unpack('>II',self.read(8,end))
        if not (0<w<=4096 and 0<h<=4096 and w*h<=4194304 and n<=w*h*4*1.01+1024):
            raise ValueError('Android 画面尺寸无效')
        # The producer cannot advance without the next F. Keep a private snapshot for GTK
        # so resizing, delayed paint and input pipelining never read a partially written frame.
        pixels=self.shared[:w*h*4] if shared else unpack(self.read(n,end),w*h*4)
        self.cached=GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(pixels),GdkPixbuf.Colorspace.RGB,True,8,w,h,w*4)
        return self.cached
