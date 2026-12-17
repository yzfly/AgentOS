"""Only the logged-in local UID can request its own optional Android environment."""
import base64,hashlib,json,os,re,secrets,select,socket,struct,tempfile,threading,time
from pathlib import Path

ROOT=Path('/run/agentos/android')
STATE=Path('/var/lib/agentos/android')
CHANNEL='org.agentos.android'
MAX=180000
def endpoint(uid):
    return ROOT/(str(uid)+'.sock')

def request(action):
    if action not in ('enable','disable'):raise ValueError('无效的 Android 请求')
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(205)
        s.connect(str(endpoint(os.getuid())))
        s.sendall(action.encode()+b'\n')
        result=s.makefile('rb').readline(512)
        if result!=b'OK\n':raise ValueError('无法切换 Android 环境，请稍后重试。现有数据会保留。')

def channel():
    for path in Path('/sys/class/virtio-ports').glob('vport*'):
        if re.fullmatch(r'vport\d+p\d+',path.name) and (path/'name').is_file() and (path/'name').read_text().strip()==CHANNEL:
            return Path('/dev')/path.name

def save(path,data,gid=None):
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data)
            if gid is not None:
                os.fchown(f.fileno(),0,gid)
                os.fchmod(f.fileno(),0o640)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:Path(tmp).unlink(missing_ok=True)

def account(user):
    # Identity is tied to this Linux account on this disk, never supplied by the desktop.
    STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    path=STATE/(str(user.pw_uid)+'-'+user.pw_name)
    if not path.exists():save(path,secrets.token_hex(24).encode())
    identity=path.read_text()
    if not re.fullmatch('[a-f0-9]{48}',identity):raise ValueError('账户标识无效')
    return identity

class Session:
    def __init__(self,user):
        self.user=user
        self.uid=user.pw_uid
        self.file=ROOT/(str(self.uid)+'.json')
        self.apk=ROOT/(str(self.uid)+'.apk')
        self.path=endpoint(self.uid)
        self.thread=None
        self.server=None
        self.fd=None
        self.active=False
        self.stopping=threading.Event()

    def start(self):
        port=channel()
        if not port:return
        self.identity=account(self.user)
        ROOT.mkdir(mode=0o755,parents=True,exist_ok=True)
        ROOT.chmod(0o755)
        self.fd=os.open(port,os.O_RDWR|os.O_NONBLOCK|os.O_NOFOLLOW)
        self.server=socket.socket(socket.AF_UNIX)
        self.path.unlink(missing_ok=True)
        self.server.bind(str(self.path))
        self.path.chmod(0o600)
        os.chown(self.path,self.uid,self.user.pw_gid)
        self.server.listen(1)
        self.server.settimeout(.25)
        self.thread=threading.Thread(target=self.serve,daemon=True)
        self.thread.start()

    def call(self,action):
        seq=secrets.token_hex(12)
        payload=json.dumps(dict(account=self.identity,action=action,id=seq)).encode()+b'\n'
        if os.write(self.fd,payload)!=len(payload):raise OSError('short write')
        end=time.monotonic()+180
        buf=b''
        while time.monotonic()<end:
            if not select.select([self.fd],[],[],1)[0]:continue
            block=os.read(self.fd,8192)
            if not block:raise OSError('link closed')
            buf+=block
            if len(buf)>MAX:raise ValueError('large reply')
            while b'\n' in buf:
                line,buf=buf.split(b'\n',1)
                msg=json.loads(line)
                if msg.get('id')!=seq:continue
                if msg.get('ok') is not True:raise ValueError('Android host unavailable')
                return msg
        raise TimeoutError('Android host timeout')

    def revoke(self):
        self.file.unlink(missing_ok=True)
        self.apk.unlink(missing_ok=True)
        if self.active:
            self.call('disable')
            self.active=False

    def enable(self):
        if self.active and self.file.exists():return
        self.active=True
        try:
            msg=self.call('enable')
            if self.stopping.is_set():raise ValueError('session closed')
            data=base64.b64decode(msg['apk'],validate=True)
            digest=hashlib.sha256(data).hexdigest()
            if digest!=msg['digest'] or not data.startswith(b'PK'):raise ValueError('invalid package')
            packet=dict(serial=msg['serial'],connect=True,profile=msg['profile'],session=secrets.token_hex(16),
                        apps={'personal':[dict(version='1.0',file=str(self.apk),sha256=digest)]})
            if 'stream' in msg:packet['stream']=msg['stream']
            from android_control import Runtime
            Runtime(packet)
            save(self.apk,data,self.user.pw_gid)
            save(self.file,json.dumps(packet).encode(),self.user.pw_gid)
        except Exception:
            self.revoke()
            raise

    def serve(self):
        while not self.stopping.is_set():
            try:conn,_=self.server.accept()
            except socket.timeout:continue
            except OSError:break
            with conn:
                try:
                    conn.settimeout(2)
                    _,uid,_=struct.unpack('3i',conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
                    if uid!=self.uid:raise PermissionError()
                    line=conn.makefile('rb').readline(16)
                    if line==b'enable\n':self.enable()
                    elif line==b'disable\n':self.revoke()
                    else:raise ValueError('invalid request')
                    conn.sendall(b'OK\n')
                except Exception as e:
                    print('AgentOS | Android request failed',type(e).__name__,flush=True)
                    try:conn.sendall(b'ERROR\n')
                    except OSError:pass

    def close(self):
        self.stopping.set()
        if self.server:
            self.server.close()
            self.path.unlink(missing_ok=True)
        if self.thread and self.thread.is_alive():self.thread.join()
        if self.fd is not None:
            try:self.revoke()
            finally:os.close(self.fd)
