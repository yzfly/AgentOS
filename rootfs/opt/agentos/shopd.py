"""Small root broker for the system's signed Alpine packages, never user paths or commands."""
import json,os,shutil,socket,socketserver,struct,subprocess,sys,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import apps,catalog
LOCK=threading.Lock()
JOBS={}
BRIDGE=('xorg-server-xephyr','ratpoison','xdotool','xclip')
# Alpine 3.23 ships librelogo.xcd with the common files. It requires
# writer.xcd even for headless Calc startup. Keep Writer available.
OFFICE_CLIENTS=('libreoffice-calc','libreoffice-impress')
# The standalone vlc package only supplies non-Qt frontends on Alpine.
def packages(key):
    if key=='vlc':return ['vlc','vlc-qt']
    return [key,'libreoffice-writer'] if key in OFFICE_CLIENTS else [key]
def job(state,message):return dict(state=state,message=message)
def apk(args):
    env=dict(PATH='/usr/sbin:/usr/bin:/sbin:/bin',HOME='/root',LANG='C.UTF-8')
    try:proxy=catalog.proxy((catalog.STORE/'system-proxy').read_text())
    except (OSError,ValueError):proxy=''
    if proxy.startswith('http://'):env.update(http_proxy=proxy,https_proxy=proxy)
    p=subprocess.run(['/sbin/apk','--no-cache','--no-interactive',*args],
        text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=1200,env=env,cwd='/')
    print('apk',args,p.stdout[-1800:],flush=True)
    if p.returncode:
        if 'No space left' in p.stdout:raise ValueError('磁盘空间不足，请清理后重试')
        if 'signature' in p.stdout.lower():raise ValueError('软件包签名校验失败')
        raise ValueError('安装服务操作失败，请检查系统代理、网络及可用空间后重试')
def transact(op,key):
    if key==apps.OCR_KEY:
        if op!='install':raise ValueError('只允许安装本地票据识别组件')
        if shutil.disk_usage('/').free<180*1024**2:raise ValueError('磁盘可用空间不足')
        JOBS[key]=job('busy','正在安装中英文识别组件')
        apk(['add',*apps.OCR_PACKAGES])
        if not all(part in apps.version_map() for part in apps.OCR_PACKAGES):
            raise ValueError('未能验证识别组件')
        return '中英文票据识别已就绪'
    app=apps.item(key)
    old=apps.version_map()
    if op=='remove':
        if key=='libreoffice-writer' and any(p in old for p in OFFICE_CLIENTS):
            raise ValueError('Calc 或 Impress 正在使用 Writer 组件，请先卸载这些应用')
        removing=[p for p in packages(key) if p in old and (p==key or p=='vlc-qt')]
        if removing:apk(['--no-network','--repositories-file','/opt/agentos/offline.repositories','del',*removing])
        if key in apps.version_map():raise ValueError('其他软件仍需要该组件')
        return '已从系统卸载，保留个人文件'
    if op=='update' and key not in old:raise ValueError('请先安装应用')
    if shutil.disk_usage('/').free < (64 if app['offline'] else 700)*1024**2:
        raise ValueError('剩余空间过少，请先清理磁盘')
    if not all(p in old for p in BRIDGE):
        JOBS[key]=job('busy','正在配置应用窗口')
        files=[str(p) for p in sorted(apps.PACKS.glob('*.apk')) if not p.name.startswith(('galculator-','geany-'))]
        if not files:raise ValueError('缺少窗口运行库')
        apk(['--no-network','--repositories-file','/opt/agentos/offline.repositories','add',*files])
        apk(['--no-network','--repositories-file','/opt/agentos/offline.repositories','add',*BRIDGE,'xcb-util','xcb-util-wm','xcb-util-image','xcb-util-keysyms','xcb-util-renderutil'])
    if op=='install' and key not in old and app['offline']:
        JOBS[key]=job('busy','正在验证本机安装包')
        path=next(apps.PACKS.glob(key+'-*.apk'))
        apk(['--no-network','--repositories-file','/opt/agentos/offline.repositories','add',str(path)])
        apk(['--no-network','--repositories-file','/opt/agentos/offline.repositories','add',key])
    elif op=='update' or any(p not in old for p in packages(key)):
        JOBS[key]=job('busy','正在从 Alpine 检查和安装软件包')
        apk(['add',*(['--upgrade'] if op=='update' else []),*packages(key)])
    current=apps.version_map().get(key)
    if not current or not Path('/usr/bin',app['exe']).is_file():raise ValueError('未能验证程序入口')
    return ('已是当前版本 ' if current==old.get(key) else '已安装 ')+current
def run(op,key):
    try:JOBS[key]=job('done',transact(op,key))
    except ValueError as exc:JOBS[key]=job('error',str(exc))
    except Exception as exc:
        print('package transaction failed',type(exc).__name__,flush=True)
        JOBS[key]=job('error','操作未完成，请检查网络或稍后重试')
    finally:LOCK.release()
def handle(data,uid):
    if not 1000<=uid<60000:raise ValueError('需要本机账户')
    key=data['key'];op=data['op']
    if key==apps.OCR_KEY and op not in ('install','status'):raise ValueError('不支持此操作')
    if key!=apps.OCR_KEY and apps.item(key)['kind']!='native':raise ValueError('需要原生应用')
    if op=='status':return JOBS.get(key,job('idle',''))
    if uid!=1000:raise ValueError('仅首位用户可修改全机应用')
    if op not in ('install','update','remove'):raise ValueError('不支持此操作')
    if not LOCK.acquire(False):raise ValueError('另一项安装正在进行，请稍后重试')
    JOBS[key]=job('busy','准备软件包')
    threading.Thread(target=run,args=(op,key),daemon=True).start()
    return JOBS[key]
class Client(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(3)
        uid=struct.unpack('3i',self.request.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1]
        try:result=handle(json.loads(self.rfile.readline(1024)),uid)
        except (KeyError,TypeError,ValueError) as e:result=dict(error=str(e))
        self.wfile.write(json.dumps(result,ensure_ascii=False).encode()+b'\n')
if __name__=='__main__':
    os.umask(0o022)
    Path(apps.SOCK).unlink(missing_ok=True)
    with socketserver.UnixStreamServer(apps.SOCK,Client) as server:
        os.chmod(apps.SOCK,0o666)
        server.serve_forever()
