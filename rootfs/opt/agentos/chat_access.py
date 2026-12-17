"""The login broker owns the shared port. Only the active approved user gets a socket."""
from pathlib import Path
import contextlib, json, os, pwd, secrets, select, socket, stat, struct, threading, time

PORT=Path('/dev/virtio-ports/org.agentos.chat.shared')
MARK=Path('/run/agentos/chat-shared')
SOCKET=Path('/run/agentos/chat-active.sock')
GRANTS=Path('/var/lib/agentos/chat-grants')

def available():
    if not MARK.is_file():return False
    try:s=PORT.stat()
    except OSError:return False
    return stat.S_ISCHR(s.st_mode) and s.st_uid==0 and s.st_mode&0o777==0o600

def grant_file(user):
    if not 1000<=user.pw_uid<60000:raise ValueError('无效的本机账户')
    return GRANTS/str(user.pw_uid)

def permitted(user):
    if user.pw_uid==1000:return True
    try:return grant_file(user).read_text()==user.pw_name
    except (OSError,ValueError):return False

def change(user,allow):
    if not available() or user.pw_uid==1000 or type(allow)!=bool:
        raise ValueError('无法修改此账户的加速权限')
    file=grant_file(user)
    GRANTS.mkdir(mode=0o700,exist_ok=True)
    if not allow:file.unlink(missing_ok=True)
    else:
        tmp=file.with_suffix('.new')
        try:
            with tmp.open('x') as f:
                f.write(user.pw_name)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp,file)
        finally:tmp.unlink(missing_ok=True)
    directory=os.open(GRANTS,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(directory)
    finally:os.close(directory)

def exchange(fd,op,timeout):
    key=secrets.token_hex(16)
    frame=b'\n'+json.dumps([key,op,None],separators=(',',':')).encode()+b'\n'
    expected=b'["'+key.encode()+b'","result",true]'
    buf=bytearray()
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        r,w,_=select.select([fd],[fd] if frame else [],[],.25)
        if w:
            n=os.write(fd,frame)
            if not n:raise OSError('closed')
            frame=frame[n:]
        if r:
            b=os.read(fd,65536)
            if not b:raise OSError('closed')
            buf.extend(b)
            while b'\n' in buf:
                line,_,tail=buf.partition(b'\n')
                buf=tail
                if not frame and line==expected:return
            if len(buf)>4096:buf.clear()
    raise TimeoutError('session handoff')

def pump(fd,peer,stop):
    peer.setblocking(False)
    remote=peer.fileno()
    other={fd:remote,remote:fd}
    output={fd:bytearray(),remote:bytearray()}
    while not stop.is_set():
        reads=[i for i in other if len(output[other[i]])<131072]
        writes=[i for i in other if output[i]]
        r,w,_=select.select(reads,writes,[],.2)
        for i in w:
            try:n=os.write(i,output[i])
            except BlockingIOError:continue
            if not n:return
            del output[i][:n]
        for i in r:
            try:block=os.read(i,32768)
            except BlockingIOError:continue
            if not block:return
            output[other[i]].extend(block)

class Channel:
    def __init__(self,user):
        self.user=user
        self.stop=threading.Event()
        self.thread=self.fd=self.server=None

    def start(self):
        if not available() or not permitted(self.user):return
        self.fd=os.open(PORT,os.O_RDWR|os.O_NONBLOCK|os.O_NOCTTY)
        exchange(self.fd,'enter',45)
        self.server=socket.socket(socket.AF_UNIX)
        SOCKET.unlink(missing_ok=True)
        self.server.bind(str(SOCKET))
        SOCKET.chmod(0o600)
        os.chown(SOCKET,self.user.pw_uid,self.user.pw_gid)
        self.server.listen(1)
        self.server.settimeout(.2)
        self.thread=threading.Thread(target=self.serve,daemon=True)
        self.thread.start()
        print('AgentOS | personal model granted uid',self.user.pw_uid,flush=True)

    def serve(self):
        while not self.stop.is_set():
            try:
                with self.server.accept()[0] as peer:
                    _,uid,_=struct.unpack('3i',peer.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
                    if uid==self.user.pw_uid:pump(self.fd,peer,self.stop)
            except socket.timeout:continue
            except OSError:break

    def close(self):
        self.stop.set()
        if self.thread:self.thread.join()
        if self.server:
            self.server.close()
            SOCKET.unlink(missing_ok=True)
        if self.fd is not None:
            try:exchange(self.fd,'leave',10)
            except OSError:print('AgentOS | personal model disconnect not confirmed',flush=True)
            finally:os.close(self.fd)
            self.fd=None
