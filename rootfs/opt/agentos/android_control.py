"""A single dedicated Android runtime, with pinned application identities."""
import secrets,hashlib,ipaddress,json,os,re,shutil,subprocess,tempfile,time
from pathlib import Path
import android_port,android_stream
from concurrent.futures import ThreadPoolExecutor

CATALOG={
    'work':('随手记 · 工作','io.agentos.preview.notes.work'),
    'personal':('随手记 · 个人','io.agentos.preview.notes.personal'),
    'reader':('轻阅','com.yzfly.lightread.debug')
}
def primary(key):
    return key.removesuffix('@2')

def title(key):
    return CATALOG[primary(key)][0]+(' · 分身' if key.endswith('@2') else '')

def command(action,key='',text=''):
    if action not in ('list','show','status','enable','disable','open','resume','install','update','remove','stop','append','read'):raise ValueError('不支持的 Android 操作')
    if action in ('list','show','status','enable','disable'):
        if key or text:raise ValueError('请勿提供额外参数')
    elif not isinstance(key,str) or primary(key) not in CATALOG:raise ValueError('未知 Android 应用')
    if action=='read':
        import android_documents as docs
        if primary(key)!='reader':raise ValueError('请选择轻阅或轻阅分身')
        docs.validate(text)
    elif action=='append':
        if primary(key)=='reader' or not isinstance(text,str) or not text.strip() or len(text.encode())>2048 or any(not c.isprintable() and c!='\n' for c in text):
            raise ValueError('仅可向便笺添加 1 至 2048 字节的普通文本')
    elif text:raise ValueError('请勿提供额外文本')
    return dict(op='android',action=action,key=key,text=text)

def settings():
    # Only the system may provision a runtime. Never search for available ADB devices.
    file=Path('/run/agentos/android')/(str(os.getuid())+'.json')
    if not file.exists():return
    for p in [file,*file.parents]:
        if p.is_symlink() or p.stat().st_uid!=0 or p.stat().st_mode&0o022:raise ValueError('Android 配置权限异常')
    if file.stat().st_mode&0o007 or file.stat().st_size>65536:raise ValueError('Android 配置权限异常')
    return json.loads(file.read_text())

def runtime_for(config):
    if not isinstance(config,dict):raise ValueError("Android 配置无效")
    if config.get('kind')=='shared-kernel-v1':
        from android_local import Local
        return Local(config)
    if not shutil.which('adb'):raise ValueError('缺少 Android 连接组件')
    return Runtime(config)

def configured():
    try:
        cfg=settings()
        return bool(cfg and runtime_for(cfg))
    except (KeyError,OSError,TypeError,ValueError):return False

def kernel_info():
    """Binder capability and runtime provisioning are independent of each other."""
    import stat
    machine=os.uname()
    try:
        binder=any(line.split()[-1:]==['binder'] for line in Path('/proc/filesystems').read_text().splitlines())
    except OSError:
        binder=False
    verified=False
    if binder:
        marker=Path('/run/agentos/binder-verified')
        try:
            for entry in (marker,*marker.parents):
                meta=entry.lstat()
                if meta.st_uid or meta.st_mode&0o022 or stat.S_ISLNK(meta.st_mode):
                    raise ValueError('unexpected owner or permissions')
            meta=marker.lstat()
            if stat.S_ISREG(meta.st_mode) and meta.st_size<128:
                verified=marker.read_text().strip()==machine.release
        except (OSError,ValueError):
            pass
    return dict(machine=machine.machine,kernel=machine.release,binderfs=binder,
                ipcVerifiedThisBoot=verified,runtimeConfigured=configured())

def sha(data):
    return hashlib.sha256(data).hexdigest()

class Runtime:
    def __init__(self,config,*,read_config=None):
        self.read_config=read_config
        self.serial=config['serial']
        if not re.fullmatch(r'[0-9]+(?:\.[0-9]+){3}:5555',self.serial):raise ValueError('Android 运行环境地址无效')
        self.connect=config.get('connect',False)
        self.stream=config.get('stream')
        if self.stream is not None:android_stream.location(self.stream)
        self.dynamic=bool(config.get('session'))
        address=ipaddress.IPv4Address(self.serial.split(':')[0])
        if type(self.connect) is not bool or (self.connect and not any(address in ipaddress.IPv4Network(block)
                for block in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','127.0.0.0/8'))):
            raise ValueError('仅允许连接已配置的本地运行环境')
        self.documents=config.get('documents')
        if self.documents is not None and not re.fullmatch('[0-9a-f]{64}',self.documents):
            raise ValueError('文件组件摘要无效')
        self.apps=config['apps']
        if not self.apps or set(self.apps)-set(CATALOG):raise ValueError('Android 应用清单无效')
        for key,versions in self.apps.items():
            if not 1<=len(versions)<=2:raise ValueError('请检查 Android 版本清单')
            for v in versions:
                if not re.fullmatch('[0-9a-f]{64}',v['sha256']):raise ValueError('未提供有效的安装包摘要')
                if not re.fullmatch(r'[0-9.]{1,15}',v['version']):raise ValueError('版本号无效')
                if key=='reader' and (self.documents or v.get('file')):
                    import android_documents as docs
                    if not self.documents or len(versions)!=1 or v['sha256']!=docs.DIGEST or v['version']!=docs.VERSION:
                        raise ValueError('轻阅版本未通过验证')
        self.profile=config.get('profile')
        self.targets={key:0 for key in self.apps}
        if self.profile is not None:
            pr=self.profile
            if (not isinstance(pr,dict) or set(pr)!={'id','serial','apps','name'} or
                not isinstance(pr['name'],str) or not re.fullmatch('AgentOS-[0-9a-f]{12}',pr['name']) or
                type(pr['id']) is not int or not 10<=pr['id']<=21473 or
                type(pr['serial']) is not int or pr['serial']<1 or
                not isinstance(pr['apps'],list) or not pr['apps'] or
                any(not isinstance(k,str) or k not in self.apps for k in pr['apps'])):
                raise ValueError('分身配置无效')
            self.targets.update({k+'@2':pr['id'] for k in pr['apps']})
        self.identity=sha(json.dumps(config,sort_keys=True).encode())

    def guard(self):
        current=(self.read_config or settings)()
        if not current or sha(json.dumps(current,sort_keys=True).encode())!=self.identity:
            raise ValueError('Android 配置已改变，请重新登录')

    def disconnect(self):
        if not self.dynamic:return
        try:
            subprocess.run(['adb','disconnect',self.serial],stdin=subprocess.DEVNULL,capture_output=True,timeout=4)
        except (OSError,subprocess.TimeoutExpired):pass

    def reconnect(self):
        # A stopped container can return at the same address with a new ADB transport.
        until=time.monotonic()+20
        def run(*args):
            self.guard()
            return subprocess.run(['adb',*args],stdin=subprocess.DEVNULL,capture_output=True,
                                  timeout=max(.1,min(4,until-time.monotonic())))
        while time.monotonic()<until:
            self.disconnect()
            try:
                if not run('connect',self.serial).returncode:
                    state=run('-s',self.serial,'get-state')
                    if not state.returncode and state.stdout.strip()==b'device':
                        ready=run('-s',self.serial,'shell','getprop','sys.boot_completed')
                        if not ready.returncode and ready.stdout.strip()==b'1':return
            except subprocess.TimeoutExpired:pass
            time.sleep(.5)
        raise ValueError('Android 连接尚未就绪，请重新启用')

    def adb(self,*args,data=None):
        self.guard()
        if self.connect and self.dynamic:
            self.reconnect()
            self.guard()
            self.connect=False
        elif self.connect:
            result=subprocess.run(['adb','connect',self.serial],stdin=subprocess.DEVNULL,capture_output=True,timeout=12)
            if result.returncode or result.stdout.decode(errors='replace').strip() not in ('connected to '+self.serial,'already connected to '+self.serial):
                raise ValueError('专用 Android 运行环境连接失败')
            self.connect=False
            self.guard()
        return subprocess.run(['adb','-s',self.serial,*args],input=data,stdin=None if data is not None else subprocess.DEVNULL,capture_output=True,timeout=35)

    def shell(self,*args):
        result=self.adb('shell',*args)
        if result.returncode:raise ValueError('无法访问 Android 运行环境')
        return result.stdout.decode(errors='replace').strip()

    def check_input(self,reader):
        self.guard()
        names,current,details=reader.users()
        self.validate_users(names,lambda:current,lambda:details,True)
        self.guard()

    def check(self,unlocked=True):
        self.validate_users(self.shell('pm','list','users'),lambda:self.shell('am','get-current-user'),
                            lambda:self.shell('dumpsys','user'),unlocked)

    def validate_users(self,names,current,details,unlocked):
        lines=[line.strip() for line in names.splitlines()
               if line.strip() and line.strip()!='Users:']
        users=set(self.targets.values())
        if len(lines)!=len(users) or any(not any(line.startswith('UserInfo{'+str(u)+':') for line in lines) for u in users):
            raise ValueError('需要独占的 Android 环境，发现未授权用户或缺少指定资料')
        if current()!='0':raise ValueError('Android 用户已切换，操作已中止')
        if self.profile:
            uid,serial=self.profile['id'],self.profile['serial']
            blocks=re.split(r'(?m)^\s*UserInfo\{',details())[1:]
            found=[b for b in blocks if b.startswith(str(uid)+':')]
            if len(found)!=1 or not re.fullmatch(str(uid)+':'+re.escape(self.profile['name'])+r':[0-9a-f]+\} serialNo='+str(serial)+r' isPrimary=false parentId=0',found[0].splitlines()[0].strip()):
                raise ValueError('分身资料标识已变化，请检查配置')
            info=[line.strip() for line in found[0].splitlines()]
            if 'Type: android.os.usertype.profile.MANAGED' not in info or (unlocked and 'State: RUNNING_UNLOCKED' not in info):
                raise ValueError('分身资料未启动或未解锁')

    def package_info(self,package,user):
        lines=self.shell('pm','list','packages','--user',str(user),package).splitlines()
        if 'package:'+package not in lines:
            if any(not v.startswith('package:') for v in lines):raise ValueError('无法核对安装状态')
            return None
        path=self.shell('pm','path','--user',str(user),package)
        if not re.fullmatch(r'package:/data/app/[A-Za-z0-9_~.=+/-]+/base\.apk',path):raise ValueError('应用安装路径无法验证')
        digest=self.shell('sha256sum',path[8:]).split()[0]
        return path,digest

    def running(self,package,user):
        lines=self.shell('ps','-A','-o','UID,NAME').splitlines()
        if not lines or lines[0].split()!=['UID','NAME']:raise ValueError('无法核对进程归属')
        for line in lines[1:]:
            parts=line.split()
            if len(parts)==2 and parts[1]==package:
                if not parts[0].isdigit():raise ValueError('无法核对进程归属')
                if int(parts[0])//100000==user:return True
        return False

    def _package(self,key):
        if key not in self.targets:raise ValueError('应用或分身未授权')
        base=primary(key)
        package=CATALOG[base][1]
        versions=self.apps[base]
        self.check()
        main=self.package_info(package,0)
        extra=self.package_info(package,self.profile['id']) if self.profile else None
        if extra and (extra!=main or base+'@2' not in self.targets):
            raise ValueError('分身安装状态无法确认，已停止操作')
        if not main and 'package:'+package in self.shell('pm','list','packages','-u',package).splitlines():
            raise ValueError('检测到已有安装记录，禁止覆盖')
        index=-1
        if main:
            index=next((i for i,v in enumerate(versions) if v['sha256']==main[1]),None)
            if index is None:raise ValueError('已安装版本与可信清单不符，已禁止操作')
        return main,extra,index

    def inspect(self,key):
        # Never reuse a listing's snapshot to authorize an action.
        return self._describe(key,*self._package(key))

    def _describe(self,key,main,extra,index):
        base=primary(key)
        user=self.targets[key]
        package=CATALOG[base][1]
        versions=self.apps[base]
        installed=bool(extra if user else main)
        running=installed and self.running(package,user)
        managed=base!='reader' or bool(user) or bool(versions[0].get('file'))
        new=None
        if user:
            if main and not extra:new=versions[index]
        elif index+1<len(versions) and versions[index+1].get('file'):
            new=versions[index+1]
        return dict(key=key,name=title(key),package=package,installed=installed,
                    version=versions[index]['version'] if installed else '',
                    next=new['version'] if new else '',managed=managed,running=running,
                    canRead=bool(base=='reader' and self.documents),
                    clone=bool(user),hasClone=bool(extra) and not user,source=base,
                    sha256=new['sha256'] if new else main[1] if main else '',
                    revision=sha(f'{self.identity}/{key}/{index}/{main}/{extra}/{running}'.encode()))

    def listing(self):
        rows=[]
        for base in self.apps:
            snapshot=None
            for key in (base,base+'@2'):
                if key not in self.targets:continue
                try:
                    if snapshot is None:snapshot=self._package(key)
                    item=self._describe(key,*snapshot)
                    if not item['clone'] or item['installed'] or item['next']:rows.append(item)
                except (ValueError,OSError,subprocess.TimeoutExpired) as error:
                    rows.append(dict(key=key,name=title(key),error=str(error) if isinstance(error,ValueError) else '运行环境不可用'))
                    break
        return dict(available=any('error' not in r for r in rows),items=rows,multi=bool(self.profile))

    def stop(self,key):
        package=CATALOG[primary(key)][1]
        user=self.targets[key]
        self.check()
        self.shell('am','force-stop','--user',str(user),package)
        for _ in range(12):
            if not self.running(package,user):return
            time.sleep(.15)
        raise ValueError('尚未确认应用退出')

    def execute(self,req):
        key,action=req['key'],req['action']
        if action=='resume':raise ValueError('只能继续当前桌面的窗口')
        if key not in self.targets:raise ValueError('应用未提供')
        user=self.targets[key]
        before=self.inspect(key)
        if before['revision']!=req['revision']:raise ValueError('Android 应用状态有变化，请刷新并重新确认')
        package=before['package']
        if action!='install' and not before['installed']:raise ValueError('请先安装应用')
        if action=='read':
            if not before['canRead']:raise ValueError('本环境不提供文档传送')
            import android_documents as docs
            return dict(before,document=docs.prepare(self,key,req['text'],req.get('approved')))
        if action in ('open','append'):return before
        if action=='stop':
            self.stop(key)
        elif not before['managed']:raise ValueError('该应用由运行环境管理')
        elif action=='remove':
            if before['hasClone']:raise ValueError('请先移除分身，再卸载主应用')
            self.stop(key)
            self.check()
            if self.shell('pm','uninstall','--user',str(user),package)!='Success':raise ValueError('卸载未完成')
        elif user:
            if action!='install' or before['installed'] or not before['next']:raise ValueError('请从主应用管理版本')
            self.check()
            self.shell('cmd','package','install-existing','--user',str(user),package)
        elif action in ('install','update'):
            if not before['next'] or before['installed']!=(action=='update'):raise ValueError('没有可用的安装版本')
            version=next(v for v in self.apps[key] if v['sha256']==before['sha256'])
            with Path(version['file']).open('rb') as src:body=src.read(32*1024**2+1)
            if len(body)>32*1024**2 or sha(body)!=before['sha256']:raise ValueError('安装包校验失败')
            with tempfile.TemporaryDirectory() as tmp:
                file=Path(tmp)/'approved.apk'
                file.write_bytes(body)
                result=self.adb('install',*(['-r'] if action=='update' else []),'--user','0',str(file))
            if result.returncode or b'Success' not in result.stdout:raise ValueError('Android 安装失败，请核对运行环境和签名')
        else:raise ValueError('未知操作')
        after=self.inspect(key)
        if action=='remove' and after['installed']:raise ValueError('未能验证卸载结果')
        if action in ('install','update') and after['version']!=before['next']:raise ValueError('安装版本验证失败')
        if action=='stop' and after['running']:raise ValueError('应用仍在运行')
        return after

class Manager:
    def __init__(self,desk):
        self.desk=desk
        self.worker=ThreadPoolExecutor(max_workers=1)
        self.view=self.parked=None
        self.busy=self.closed=False
        self.launched=set()
        self.layout=None
        self.runtime=None
        self.error='尚未配置此账户的专用 Android 运行环境'
        try:
            config=settings()
            if config:
                runtime=runtime_for(config)
                if hasattr(runtime,'attach'):runtime.attach()
                self.runtime=runtime
        except Exception:self.error='请检查 Android 运行环境配置'

    def hide(self,remember=False):
        from gi.repository import GLib
        view=self.view
        if not view or self.desk.stack.get_visible_child_name()!='android':return
        keep=remember and view.ready and view.app.enabled and not self.closed
        view.hide()
        if not keep:return
        # Sample focus after pending input drains. Rotation may have replaced the
        # original launch window. The desktop never serializes a frame or a title.
        tag=view.epoch
        def store(future):
            if self.closed or self.view is not view or view.epoch!=tag:return False
            try:window=future.result()
            except Exception:return False
            self.parked=(window,secrets.token_hex(16))
            self.desk.status.location()
            return False
        view.work.submit(view.app._focused).add_done_callback(lambda f:GLib.idle_add(store,f))

    def candidate(self):
        if (not self.parked or self.closed or not self.runtime or not self.view
                or not self.view.app.enabled or self.desk.stack.get_visible_child_name()!='agent'):return
        key=self.view.key
        return dict(key=key,name=title(key),revision=self.parked[1])

    def resume(self,req,done):
        item=self.candidate()
        if not item or item['key']!=req['key'] or item['revision']!=req['revision']:
            return done('上次的窗口已变化，请重新选择',None)
        view,rt=self.view,self.runtime
        key,window=item['key'],self.parked[0]
        self.parked=None
        self.busy=True
        def verify():
            view.app.authorize()
            current=rt.inspect(key)
            if (not current['running'] or current['version']!=view.version
                    or view.app.user!=rt.targets[key] or view.app.package!=current['package']
                    or view.app._focused()!=window):
                raise PermissionError('上次的窗口已关闭')
            return window
        def finish(error):
            self.busy=False
            if self.closed:return
            if error:
                if self.view is view and self.desk.stack.get_visible_child_name()=='android':view.hide()
                self.desk.status.location()
                return done('无法继续原窗口，请从应用商店重新打开',None)
            done(None,dict(key=key,status='resumed',version=view.version))
        try:view.open(callback=finish,resume=verify)
        except Exception:finish(True)

    def discard(self):
        if self.parked:
            self.parked=None
            self.desk.status.location()
        if self.view:
            self.view.close()
            self.view=None

    def status(self):
        available=android_port.endpoint(os.getuid()).is_socket() and bool(shutil.which('adb'))
        info=dict(supported=available,enabled=bool(self.runtime),busy=self.busy,kernel=kernel_info())
        view=self.view
        item=self.candidate()
        if view and getattr(view,'cancel_prepare',None) and self.busy:
            info['opening']=dict(key=view.key,phase='preparing')
        if item:
            try:self.runtime.guard()
            except (OSError,ValueError):return info
            info['resume']=item
        if (self.runtime and view and view.ready and view.app.enabled and view.stats
                and self.desk.stack.get_visible_child_name()=='android'):
            try:self.runtime.guard()
            except (OSError,ValueError):return info
            info['display']=dict(view.stats)
            if self.layout and view.viewport:
                _,_,w,h,pw,ph=view.viewport
                info['window']=dict(width=w,height=h,scaled=(w,h)!=(pw,ph))
        return info

    def toggle(self,action,done):
        from gi.repository import GLib
        info=self.status()
        if action not in ('enable','disable') or not info['supported']:
            return done('本设备未提供可启停的 Android 环境',None)
        if info['busy']:return done('请等待当前操作结束',None)
        if (action=='enable')==info['enabled']:return done(None,info)
        self.busy=True
        self.discard()
        self.launched.clear()
        def change():
            if action=='disable':
                self.runtime.disconnect()
                android_port.request('disable')
                return None
            android_port.request('enable')
            rt=None
            try:
                rt=Runtime(settings())
                rt.check()
                return rt
            except Exception:
                if rt:rt.disconnect()
                android_port.request('disable')
                raise
        def deliver(f):
            self.busy=False
            if self.closed:return False
            try:
                self.runtime=f.result()
                self.error='Android 已停用，已安装的应用和数据会保留。'
            except Exception as exc:
                message=str(exc) if isinstance(exc,ValueError) else '无法切换 Android 环境，请检查连接后重试。'
                done(message,None)
            else:done(None,self.status())
            return False
        self.worker.submit(change).add_done_callback(lambda f:GLib.idle_add(deliver,f))

    def invoke(self,op,d,done):
        from gi.repository import GLib
        if self.closed:return done('会话已结束',None)
        if op=='androidStatus':return done(None,self.status())
        if op=='androidSession':return self.toggle(d.get('action'),done)
        if not self.runtime:
            if op=='androidList':return done(None,dict(available=False,items=[],reason=self.error,session=self.status()))
            return done(self.error,None)
        if self.busy:return done('请等待当前 Android 操作结束',None)
        if op=='androidAction' and d.get('action')=='reviewRead':
            try:
                req=command('read',d['key'],d['text'])
                if req['key'] not in self.runtime.targets or not self.runtime.documents:raise ValueError
            except (KeyError,TypeError,ValueError):return done('请先选择受支持的轻阅实例和文档',None)
            def preview(f):
                if self.closed:return False
                try:result=f.result()
                except Exception as err:return done(str(err) if isinstance(err,ValueError) else '无法检查文档',None)
                done(None,result)
                return False
            import android_documents as docs
            self.worker.submit(lambda:docs.snapshot(req['text'])[0]).add_done_callback(lambda f:GLib.idle_add(preview,f))
            return
        if op=='androidAction':
            try:
                req=command(d['action'],d['key'],d.get('text',''))
                req['revision']=d['revision']
                if req['action']=='read':req['approved']=d['approved']
                key=req['key']
                if key not in self.runtime.targets:raise ValueError
            except Exception:return done('Android 操作参数无效',None)
            if req['action']=='resume':return self.resume(req,done)
            if req['action'] in ('open','append','read') or (self.view and self.view.app.package==CATALOG[primary(key)][1] and (self.view.app.user==self.runtime.targets[key] or req['action']=='update')):self.discard()
        prepared=None
        if op=='androidAction' and req['action'] in ('open','append') and hasattr(self.runtime,'make_app'):
            from android_view import View
            prepared=self.view=View(self.desk,self.runtime.make_app(),title(key))
            prepared.key=key
            prepared.prepare(self.runtime.cold,lambda:None if self.closed else done(None,False))
        self.busy=True
        def finish(error,value=None):
            self.busy=False
            if not self.closed:done(error,value)
        def deliver(future):
            if self.closed:return False
            if prepared:
                # Leaving during preparation consumes this request once. Even a
                # late reply cannot reopen a hidden window or deliver a draft.
                if not prepared.cancel_prepare or self.view is not prepared or self.desk.stack.get_visible_child_name()!='android':
                    prepared.end_prepare(cancelled=True)
                    self.busy=False
                    if self.view is prepared:self.discard()
                    return False
                prepared.end_prepare()
            try:
                result=future.result()
                if op=='androidList':result['session']=self.status()
                if op=='androidAction' and req['action'] in ('open','append','read'):
                    from android_view import App,View
                    if prepared:
                        prepared.app.authorize()
                        if prepared.app.package!=result['package']:raise ValueError('应用已变化，请重新打开')
                        app=prepared.app
                    else:
                        app=App(self.runtime.serial,result['package'],self.runtime.guard,user=self.runtime.targets[key],check=self.runtime.check,stream=self.runtime.stream,check_input=self.runtime.check_input)
                    app.layout=self.layout
                    self.launched.add(key)
                    app.document=result.get('document')
                    self.view=prepared or View(self.desk,app,result['name'])
                    self.view.key,self.view.version=key,result['version']
                    self.view.open(req['text'] if req['action']=='append' else '',
                        lambda err:finish(err,None if err else dict(key=key,status='received' if req['action']=='read' else 'visible',version=result['version'])))
                else:
                    if op=='androidAction' and req['action'] in ('stop','remove'):self.launched.discard(key)
                    finish(None,result)
            except Exception as error:
                if prepared and self.view is prepared:self.discard()
                finish(str(error) if isinstance(error,ValueError) else 'Android 环境暂不可用，请重试')
            return False
        def work():
            self.runtime.guard()
            return self.runtime.listing() if op=='androidList' else self.runtime.execute(req)
        self.worker.submit(work).add_done_callback(lambda f:GLib.idle_add(deliver,f))

    def close(self):
        self.closed=True
        self.discard()
        self.worker.shutdown(wait=True,cancel_futures=True)
        for key in self.launched:
            try:
                if self.runtime.inspect(key)['running']:self.runtime.stop(key)
            except Exception:print('AgentOS | Android shutdown could not be verified',key)
