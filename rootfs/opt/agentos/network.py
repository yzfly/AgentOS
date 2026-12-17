"""Per-user ClawVPN controller and session proxy environment."""
import json, os, socket, struct, subprocess, threading, time
from pathlib import Path
import catalog
ROOT=Path('/opt/agentos/runtime')
NO_PROXY='localhost,127.0.0.1,::1,10.0.2.2'
def folder():
    p=Path.home()/'.config/agentos'
    p.mkdir(parents=True,mode=0o700,exist_ok=True)
    return p
def defaults():
    return dict(mode='system',endpoint='',speech='whisper',desktop=False,auto=False,setupDone=False,setupStep=0)
def prefs():
    result=defaults()
    try:result.update(json.loads((folder()/'settings.json').read_text()))
    except (OSError,ValueError):pass
    return result
def save(obj):
    path=folder()/'settings.json'
    f=path.with_suffix('.tmp')
    f.write_text(json.dumps(obj))
    f.replace(path)
def shared():
    try:return catalog.proxy((catalog.STORE/'system-proxy').read_text())
    except (OSError,ValueError):return ''
def apply(env):
    p=prefs()
    addr={'direct':'','system':shared(),'manual':p['endpoint'],'claw':'http://127.0.0.1:17890'}.get(p['mode'],'')
    for name in ('http_proxy','https_proxy','all_proxy'):
        for k in (name,name.upper()):
            if addr:env[k]=catalog.proxy(addr)
            else:env.pop(k,None)
    env.update(no_proxy=NO_PROXY,NO_PROXY=NO_PROXY)
    return addr
def native(binary,*args):
    loader=next((p for p in (ROOT/'lib').glob('ld-linux-*.so.*') if p.is_file()),None)
    if not (ROOT/binary).is_file():raise ValueError('当前系统未配备此运行组件')
    prefix=[str(loader),'--library-path',str(ROOT/'lib')] if loader else []
    return [*prefix,str(ROOT/binary),*args]

class Claw:
    def __init__(self):
        self.process=None
        self.sock=None
    def call(self,method,**args):
        raw=json.dumps(dict(id=method,method=method,arguments=args)).encode()
        self.sock.sendall(struct.pack('<I',len(raw))+raw)
        def take(n):
            if n>8388608:raise ValueError('响应过长')
            data=self.stream.read(n)
            if len(data)!=n:raise EOFError()
            return data
        while True:
            packet=json.loads(take(struct.unpack('<I',take(4))[0]))
            if packet.get('id')==method:
                if packet.get('error'):raise ValueError('ClawVPN 配置无效，请检查代理节点和规则')
                return packet.get('result')
    def close(self):
        if self.sock:
            self.stream.close()
            self.sock.close()
            self.sock=None
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:self.process.wait(5)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait()
    def start(self):
        self.close()
        directory=folder()/'claw'
        directory.mkdir(mode=0o700,exist_ok=True)
        path=directory/'config.yaml'
        if not path.exists():raise ValueError('请先导入 ClawVPN 配置')
        endpoint=Path(os.environ['XDG_RUNTIME_DIR'])/'claw.sock'
        endpoint.unlink(missing_ok=True)
        env={k:v for k,v in os.environ.items() if not k.lower().endswith('_proxy')}
        with socket.socket(socket.AF_UNIX) as server:
            server.bind(str(endpoint));server.listen(1);server.settimeout(25)
            self.process=subprocess.Popen(native('ClawVPNCore',str(endpoint)),cwd=directory,
                  stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=env)
            try:
                self.sock,_=server.accept()
                self.sock.settimeout(45)
                self.stream=self.sock.makefile('rb')
                self.call('core.init',**{'home-dir':str(directory)})
                self.call('config.setup')
                report=self.call('listener.start')
                with socket.create_connection(('127.0.0.1',17890),timeout=3):pass
            except Exception:
                self.close()
                raise ValueError('ClawVPN 启动失败，请检查配置或端口 17890')
        threading.Thread(target=self.drain,daemon=True).start()
    def drain(self):
        try:
            while self.sock and self.sock.recv(65536):pass
        except OSError:pass

def profile(text):
    import sys
    sys.path.insert(0,str(ROOT))
    import yaml
    if len(text.encode())>2**20:raise ValueError('配置过大')
    config=yaml.safe_load(text)
    if not isinstance(config,dict) or not config.get('proxies'):raise ValueError('请粘贴含 proxies 节点的 Clash YAML')
    data={k:config[k] for k in ('proxies','proxy-groups','rules','mode') if k in config}
    data.update({'allow-lan':False,'mixed-port':17890,'bind-address':'127.0.0.1','tun':{'enable':False}})
    directory=folder()/'claw'; directory.mkdir(mode=0o700,exist_ok=True)
    (directory/'config.yaml').write_text(json.dumps(data,allow_nan=False))

# A reachability result belongs to this login, this route and this short interval.
# Passive reads never resolve a hostname, make a connection or store a history.

CHECK_HOST='www.example.com'
FRESH_SECONDS=120
_lock=threading.Lock()
_running=False
_sample=None
_epoch=0

def invalidate_check():
    global _epoch,_sample
    with _lock:
        _epoch+=1
        _sample=None

def _topology():
    def text(path):
        try:return path.read_text().strip()
        except OSError:return ''
    interfaces=tuple(sorted((p.name,text(p/'ifindex'),text(p/'carrier_changes'))
        for p in Path('/sys/class/net').glob('*') if p.name!='lo' and text(p/'operstate')=='up'))
    # Ignore volatile reference/packet counters.
    routes=tuple(tuple(row[i] for i in (0,1,2,3,6,7)) for line in text(Path('/proc/net/route')).splitlines()[1:]
                 if len(row:=line.split())>=8)
    v6=tuple(tuple(row[:6]+row[8:]) for line in text(Path('/proc/net/ipv6_route')).splitlines()
             if len(row:=line.split())>=10 and row[1]=='00')
    return interfaces,routes,v6,text(Path('/proc/net/if_inet6'))

def _context():
    mode=None
    try:
        try:p=json.loads((Path.home()/'.config/agentos/settings.json').read_text())
        except FileNotFoundError:p={}
        mode=p.get('mode','system')
        if mode=='direct':addr=''
        elif mode=='system':
            try:addr=(catalog.STORE/'system-proxy').read_text().strip()
            except FileNotFoundError:addr=''
        elif mode=='manual':
            addr=p['endpoint']
            if not addr:raise ValueError
        elif mode=='claw':addr='http://127.0.0.1:17890'
        else:raise ValueError
        addr=catalog.proxy(addr)
    except (KeyError,ValueError,TypeError,OSError,AttributeError):
        addr=None
    return mode,addr,_topology(),_epoch

def _route(mode,addr):
    if addr is None:return 'invalid'
    if not addr:return 'direct'
    if mode=='claw':return 'claw'
    return 'socks5' if addr.startswith('socks5://') else 'http'

def _clock():
    # Count suspend time, too.
    return time.clock_gettime(time.CLOCK_BOOTTIME) if hasattr(time,'CLOCK_BOOTTIME') else time.monotonic()

def check_state():
    global _sample
    with _lock:
        ctx=_context()
        info=dict(route=_route(*ctx[:2]),target=CHECK_HOST,status='unknown',checkedAt=None,latencyMs=None)
        if _running:return dict(info,status='checking')
        if ctx[1] is None:
            _sample=None
            return dict(info,status='invalid')
        if _sample:
            previous,when,result=_sample
            if previous!=ctx:
                _sample=None
            elif _clock()-when<FRESH_SECONDS:
                info.update(result)
            else:
                info.update(status='expired',checkedAt=result['checkedAt'])
        return info

def _socks_tunnel(sock):
    # Request only our fixed HTTPS target. The proxy resolves the hostname.
    def take(n):
        buf=b''
        while len(buf)<n:
            block=sock.recv(n-len(buf))
            if not block:raise ConnectionError
            buf+=block
        return buf
    sock.sendall(bytes([5,1,0]))
    if take(2)!=bytes([5,0]):raise ConnectionError
    host=CHECK_HOST.encode('ascii')
    sock.sendall(bytes([5,1,0,3,len(host)])+host+struct.pack('!H',443))
    version,code,pad,kind=take(4)
    if (version,code,pad)!=(5,0,0) or kind not in (1,3,4):raise ConnectionError
    take((take(1)[0] if kind==3 else 4 if kind==1 else 16)+2)

def _request(addr):
    import http.client as http,ssl
    from urllib.parse import urlsplit
    tls=ssl.create_default_context()
    if addr:
        proxy=urlsplit(addr)
    if addr and proxy.scheme=='http':
        conn=http.HTTPSConnection(proxy.hostname,proxy.port,context=tls,timeout=6)
        conn.set_tunnel(CHECK_HOST,443)
    else:
        conn=http.HTTPSConnection(CHECK_HOST,443,context=tls,timeout=6)
    try:
        if addr and proxy.scheme=='socks5':
            with socket.create_connection((proxy.hostname,proxy.port),timeout=6) as sock:
                _socks_tunnel(sock)
                conn.sock=tls.wrap_socket(sock,server_hostname=CHECK_HOST)
        conn.request('HEAD','/',headers={'Host':CHECK_HOST,'Connection':'close'})
        with conn.getresponse() as response:
            if 200<=response.status<300:return 'verified'
            if 300<=response.status<400:return 'redirect'
            return 'http-error'
    except ssl.SSLCertVerificationError:return 'certificate'
    except socket.gaierror:return 'dns'
    except TimeoutError:return 'timeout'
    except (OSError,http.HTTPException):return 'failed'
    finally:conn.close()

def check_once():
    global _sample,_running
    with _lock:
        if _running:raise ValueError('正在检测网络，请稍候')
        ctx=_context()
        if ctx[1] is None:raise ValueError('无法读取代理设置，请核对后再试')
        _running=True
        _sample=None
    try:
        started=_clock()
        status=_request(ctx[1])
        now=_clock()
        elapsed=round(1000*(now-started))
        with _lock:
            if _context()!=ctx:
                _sample=None
                raise ValueError('检测期间网络或代理发生变化，请重新检测')
            _sample=(ctx,now,dict(status=status,checkedAt=int(time.time()),
                latencyMs=elapsed if status=='verified' else None))
    finally:
        with _lock:_running=False
    return check_state()
