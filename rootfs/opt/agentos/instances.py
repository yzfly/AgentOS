"""User-owned application instances. Only the desktop owns the grants."""
from pathlib import Path
import os,re,shutil,stat
import apps,localtime_config

NATIVE=('geany','galculator')
ROOT=Path.home()/'.local/share/agentos/instances'
SYSTEM=Path('/')
GUEST='/home/instance'

def supported(key):
    return apps.item(key)['kind']=='web' or key in NATIVE

def identify(key,name):
    if not supported(key):raise ValueError('这款应用尚未支持多开')
    if not isinstance(name,str) or not re.fullmatch(r'[\w][\w-]{0,15}',name):
        raise ValueError('实例名可用 1 至 16 个中文、字母、数字或下划线，之后也可用短横线')
    return key,name

def folder(pair):
    key,name=identify(*pair)
    root=ROOT/key/name
    for d in (ROOT,ROOT/key,root,root/'home'):
        if d.is_symlink():raise ValueError('实例目录异常')
        if d.exists() and (not d.is_dir() or d.stat().st_uid!=os.getuid() or stat.S_IMODE(d.stat().st_mode)&0o077):
            raise ValueError('实例目录权限异常')
    return root

def records():
    if not ROOT.exists():return
    for key in apps.ITEMS:
        if supported(key) and (ROOT/key).is_dir() and not (ROOT/key).is_symlink():
            for p in sorted((ROOT/key).iterdir()):
                try:
                    pair=identify(key,p.name)
                    if (folder(pair)/'home').is_dir():yield pair
                except ValueError:continue

def create(pair):
    base=folder(pair)
    if base.exists():raise ValueError('已有同名实例')
    if len(list(records()))>=32:raise ValueError('当前账户最多保留 32 个实例，请先清理不用的实例')
    for d in (ROOT,base.parent,base):
        d.mkdir(mode=0o700,parents=True,exist_ok=d!=base)
    (base/'home').mkdir(mode=0o700)
    if pair[0]=='geany':
        (base/'home'/'notes.txt').touch(mode=0o600)

def command(action,key='',name='',user=False):
    if action=='list':return dict(op='instance',action='list')
    if action not in ('open','stop') and not (user and action in ('create','allow','revoke','remove')):
        raise ValueError('请在应用多开面板管理实例和授权')
    identify(key,name)
    return dict(op='instance',action=action,key=key,name=name)

def isolated(pair,display,authority):
    """Expose one private home, one nested X socket and a read-only runtime."""
    home=folder(pair)/'home'
    if not home.is_dir():raise ValueError('该实例不存在')
    if pair[0] not in NATIVE:raise ValueError('不支持此应用')
    sock='/tmp/.X11-unix/X'+display[1:]
    args=['bwrap','--unshare-all','--new-session','--die-with-parent','--clearenv',
          '--cap-drop','ALL','--dev','/dev','--proc','/proc','--tmpfs','/run','--tmpfs','/tmp',
          '--tmpfs','/var/tmp','--dir','/run/user','--ro-bind',sock,sock,
          '--ro-bind',str(authority),'/run/authority','--bind',str(home),GUEST]
    for path in ('usr','lib','bin','sbin','etc/fonts','etc/X11','etc/gtk-3.0','etc/xdg','etc/passwd','etc/group','etc/dbus-1','etc/machine-id','etc/localtime','var/cache/fontconfig'):
        if (SYSTEM/path).exists():args+=['--ro-bind',str(SYSTEM/path),'/'+path]
    for k,v in dict(TZ=localtime_config.current(),DISPLAY=display,XAUTHORITY='/run/authority',HOME=GUEST,USER='instance',
                    LOGNAME='instance',PATH='/usr/bin:/bin',LANG='C.UTF-8',GDK_BACKEND='x11',
                    GTK_IM_MODULE='gtk-im-context-simple',LIBGL_ALWAYS_SOFTWARE='1',
                    NO_AT_BRIDGE='1',XDG_RUNTIME_DIR='/run/user').items():
        args+=['--setenv',k,v]
    return args+['--chdir',GUEST]

def launch(pair,display,authority):
    app=['/usr/bin/'+apps.item(pair[0])['exe']]
    if pair[0]=='geany':app+=['--new-instance',GUEST+'/notes.txt']
    # The nested WM and its shortcuts share the same restrictions as the app.
    return isolated(pair,display,authority)+['/bin/sh','-ec',
        'umask 077; chmod 700 /run/user; ratpoison -f /dev/null & exec "$@"','instance',*app]

class Manager:
    def __init__(self,desk):
        self.desk=desk

    def state(self,pair):
        key,name=pair
        desk=self.desk
        web=apps.item(key)['kind']=='web'
        if web:
            running=pair in desk.views
            active=running and desk.current==pair and desk.sheet.get_visible() and desk.stack.get_visible_child_name()=='agent'
            status='running' if running else 'stopped'
        else:status,active=desk.stage.state(pair)
        return dict(key=key,name=name,kind='web' if web else 'native',status=status,
                    active=active,allowed=(folder(pair)/'agent').is_file())

    def invoke(self,d,finish,user=False):
        try:
            req=command(d['action'],d.get('key'),d.get('name'),user)
            action=req['action']
            if action=='list':
                finish(None,[self.state(p) for p in records()])
                return
            key,name=pair=(req['key'],req['name'])
            base=folder(pair)
            if action=='create':create(pair)
            if not (base/'home').is_dir():raise ValueError('请先在应用多开面板创建此实例')
            info=self.state(pair)
            if not user and not info['allowed']:raise ValueError('未授权助手操作此实例')
            if action=='allow':(base/'agent').touch(mode=0o600)
            if action=='revoke':(base/'agent').unlink(missing_ok=True)
            if action=='remove':
                if info['status']!='stopped':raise ValueError('请先关闭该实例')
                shutil.rmtree(base)
                finish(None,dict(key=key,name=name,status='removed'))
                return
            if action=='stop' and info['status']!='stopped':
                if info['kind']=='web':
                    self.desk.views[pair][0].try_close()
                else:
                    self.desk.stage.stop(pair)
                if info['kind']=='native' or pair in self.desk.views:
                    finish(None,dict(key=key,name=name,status='close-requested'))
                    return
            if action=='open':
                if info['kind']=='web':
                    if not apps.shortcut(key).is_file():raise ValueError('请先添加网页应用')
                    self.desk.browse(apps.target(key),pair)
                else:
                    if key not in apps.version_map():raise ValueError('请先安装应用')
                    self.desk.hide_browser()
                    self.desk.stage.open_instance(pair,lambda err:finish(err,None if err else self.state(pair)))
                    return
            finish(None,self.state(pair))
        except Exception as e:finish(str(e),None)
