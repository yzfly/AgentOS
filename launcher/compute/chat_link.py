"""Personal VM chat channel. Only the first OS account has the virtio port.
Model traffic uses private Unix sockets on both ends. No IP listener.
"""
import base64, contextlib, json, os, queue, secrets, select, socket, stat, threading, time
from pathlib import Path
import quickchat

PORT=Path('/dev/virtio-ports/org.agentos.chat')
SHARED=Path('/run/agentos/chat-active.sock')
MARK=Path('/run/agentos/host-chat')
ORIGIN='http://127.0.0.1:17418/v1'  # TokenCode private.rs maps this alias to AF_UNIX.
CHUNK=24576
LIMIT=8*1024*1024
STREAMS=8
FIELDS=('backend','device','native','layers','availableMiB','reason','sleeping','waking','preparing')
ROUTES={'models':b'GET /v1/models','chat':b'POST /v1/chat/completions'}

def enabled():
    if not MARK.is_file():
        try:s=SHARED.lstat()
        except OSError:return False
        return 1000<=os.getuid()<60000 and s.st_uid==os.getuid() and stat.S_ISSOCK(s.st_mode) and s.st_mode&0o777==0o600
    if os.getuid()!=1000:return False
    try:s=PORT.stat()
    except OSError:return False
    return stat.S_ISCHR(s.st_mode) and s.st_uid==1000 and s.st_mode&0o777==0o600

def encode(data):return base64.b64encode(data).decode('ascii')

def decode(data):
    if type(data)!=str or len(data)>CHUNK*4//3:raise ValueError
    return base64.b64decode(data,validate=True)

class Wire:
    def __init__(self,fd):
        self.fd=fd
        os.set_blocking(fd,False)
        self.writing=threading.Lock()
        self.stop=threading.Event()

    def send(self,key,op,value=None):
        frame=json.dumps([key,op,value],separators=(',',':')).encode()
        if len(frame)>40000:raise ValueError
        # A leading newline also discards an incomplete frame after guest logout.
        data=memoryview(b'\n'+frame+b'\n')
        with self.writing:
            until=time.monotonic()+8
            while data:
                if self.stop.is_set() or time.monotonic()>=until:raise TimeoutError
                if not select.select([],[self.fd],[],.2)[1]:continue
                try:n=os.write(self.fd,data[:8192])
                except BlockingIOError:continue
                if n<=0:raise BrokenPipeError
                data=data[n:]

    def listen(self,callback):
        buf=bytearray()
        try:
            while not self.stop.is_set():
                if not select.select([self.fd],[],[],.25)[0]:continue
                try:data=os.read(self.fd,65536)
                except BlockingIOError:continue
                if not data:break
                buf.extend(data)
                while b'\n' in buf:
                    end=buf.index(10)
                    line=bytes(buf[:end])
                    del buf[:end+1]
                    if not line or len(line)>40000:continue
                    try:
                        msg=json.loads(line)
                        if type(msg)!=list or len(msg)!=3:continue
                        key,op,value=msg
                        if type(key)!=str or len(key)!=32 or type(op)!=str:continue
                        callback(key,op,value)
                    except (ValueError,TypeError,RecursionError):continue
                if len(buf)>40000:buf.clear()
        except OSError:pass
        finally:self.stop.set()

class Guest:
    def __init__(self,session,fd=None):
        if fd is None:
            if not enabled():raise PermissionError
            if MARK.is_file():fd=os.open(PORT,os.O_RDWR|os.O_NONBLOCK|os.O_NOCTTY)
            else:
                with socket.socket(socket.AF_UNIX) as link:
                    link.settimeout(2)
                    link.connect(str(SHARED))
                    fd=link.detach()
        self.wire=Wire(fd)
        self.session=session
        self.waiting={}
        self.guard=threading.Lock()
        self.slots=threading.BoundedSemaphore(STREAMS)
        self.thread=threading.Thread(target=self.serve,daemon=True)
        self.reader=threading.Thread(target=self.wire.listen,args=(self.receive,),daemon=True)
        self.ready=threading.Event()
        self.reader.start()
        self.thread.start()

    def serve(self):
        try:
            with quickchat.listener(self.session) as server:
                server.listen(STREAMS)
                server.settimeout(.25)
                self.wire.send(secrets.token_hex(16),'reset')
                self.ready.set()
                while not self.wire.stop.is_set():
                    try:conn,_=server.accept()
                    except socket.timeout:continue
                    if not self.slots.acquire(False):
                        conn.close()
                        continue
                    threading.Thread(target=self.forward,args=(conn,),daemon=True).start()
        except (ValueError,OSError):pass
        finally:self.wire.stop.set()

    def close(self):
        self.wire.stop.set()
        self.thread.join()
        self.reader.join()
        with self.wire.writing:os.close(self.wire.fd)

    def receive(self,key,op,value):
        with self.guard:
            q=self.waiting.get(key)
            if q is None:return
            try:q.put_nowait((op,value))
            except queue.Full:
                self.waiting.pop(key)
                while not q.empty():
                    with contextlib.suppress(queue.Empty):q.get_nowait()
                q.put_nowait(('error',None))

    @contextlib.contextmanager
    def channel(self):
        key=secrets.token_hex(16)
        q=queue.Queue(128)
        with self.guard:self.waiting[key]=q
        try:yield key,q
        finally:
            with self.guard:self.waiting.pop(key,None)

    def call(self,op,value=None):
        try:
            if not self.ready.wait(2) or self.wire.stop.is_set():raise OSError
            with self.channel() as (key,q):
                self.wire.send(key,op,value)
                tag,result=q.get(timeout=450 if op=='selectChat' else 30 if op=='probe' else 2)
                if tag!='result':raise OSError
                return result
        except (queue.Empty,OSError) as e:raise ValueError('个人电脑上的模型服务暂不可用') from e

    def forward(self,conn):
        try:
            with conn, self.channel() as (key,q):
                conn.settimeout(20)
                with conn.makefile('rb') as src:
                    line=src.readline(128).rstrip(b'\r\n')
                    route=next((k for k,v in ROUTES.items() if line==v+b' HTTP/1.1'),None)
                    if not route:return
                    size=None
                    for _ in range(64):
                        h=src.readline(8192)
                        if h==b'\r\n':break
                        name,_,val=h.partition(b':')
                        if name.lower()==b'content-length':
                            if size is not None:return
                            size=int(val)
                        if name.lower()==b'transfer-encoding':return
                    else:return
                    if size is None:size=0
                    if not 0<=size<=LIMIT or bool(size)!=(route=='chat'):return
                    body=src.read(size)
                    if len(body)!=size:return
                try:
                    self.wire.send(key,route)
                    for i in range(0,size,CHUNK):
                        self.wire.send(key,'part',encode(body[i:i+CHUNK]))
                    self.wire.send(key,'go')
                    until=time.monotonic()+600
                    while time.monotonic()<until and not self.wire.stop.is_set():
                        try:tag,value=q.get(timeout=.25)
                        except queue.Empty:
                            if select.select([conn],[],[],0)[0] and not conn.recv(1,socket.MSG_PEEK):return
                            continue
                        if tag!='data':return
                        conn.sendall(decode(value))
                finally:
                    with contextlib.suppress(OSError):self.wire.send(key,'cancel')
        except (ValueError,OSError):pass
        finally:self.slots.release()
