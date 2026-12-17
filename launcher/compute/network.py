"""Per-user ClawVPN controller and session proxy environment."""
import json, os, socket, struct, subprocess, threading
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
