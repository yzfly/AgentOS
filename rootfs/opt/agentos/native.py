"""A private nested X display inside the user's TokenCode window, created on demand."""
import os,subprocess as sp,secrets,time,threading
from pathlib import Path
import gi
gi.require_version("GdkX11","3.0")
from gi.repository import Gtk,Gdk,GLib,GdkX11
import apps,workspace,instances,tempfile
from concurrent.futures import Future

def prepare_profile(key):
    # Alpine's /var/tmp is not user-writable. Keep recovery files in the
    # current home instead of a public path or the ephemeral /tmp mount.
    if key=='audacity':
        directory=Path.home()/'.local/share/audacity/recovery'
        directory.mkdir(parents=True,mode=0o700,exist_ok=True)
        cfg=Path.home()/'.config/audacity/audacity.cfg'
        cfg.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
        try:
            with cfg.open('x') as f:
                f.write(f'[Directories]\nTempDir={directory}\n')
        except FileExistsError:pass

class Stage:
    def __init__(self,desk,group=None,pair=None):
        self.group,self.pair=group,pair
        self.private=None
        self.starting=False
        self.desk=desk
        self.server=self.wm=self.seat=None
        self.running={}
        (Path.home()/'.config').mkdir(exist_ok=True,mode=0o700)
        self.env=None
        self.lock=threading.Lock()
        self.box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        bar=Gtk.Box(spacing=8)
        bar.set_border_width(6)
        self.box.pack_start(bar,False,False,0)
        self.canvas=Gtk.Socket()
        self.canvas.set_visual(Gdk.Screen.get_default().get_system_visual())
        self.canvas.set_can_focus(True)
        self.canvas.connect('plug-removed',lambda *_:True)
        self.canvas.set_hexpand(True);self.canvas.set_vexpand(True)
        self.canvas.token_input=self.input
        self.canvas.connect('key-press-event',self.forward)
        self.canvas.connect('key-release-event',self.forward)
        self.box.pack_start(self.canvas,True,True,0)
        # Start compact so a hidden X socket cannot set the initial monitor width.
        self.labels=[]
        def button(text,short,fn):
            b=Gtk.Button(label=short)
            self.labels.append((b,text,short))
            b.set_size_request(48,44)
            b.set_tooltip_text(text)
            b.get_accessible().set_name(text)
            b.set_focus_on_click(False)
            b.connect('clicked',lambda _:fn())
            bar.add(b)
        button('‹  返回 Agent','‹ 返回',self.back)
        self.label=Gtk.Label(label='正在启动')
        self.label.set_ellipsize(3)
        self.label.set_max_width_chars(25)
        bar.pack_start(self.label,True,True,0)
        if not self.pair:button('切换窗口','切换',lambda:self.control('next'))
        button('关闭窗口','关闭',lambda:self.control('delete'))
        bar.connect('size-allocate',lambda row,alloc:self.fit_width(alloc.width))
        if group:group.stack.add(self.box)
        else:desk.stack.add_named(self.box,'native')
        self.box.show_all()
        self.exec=lambda args,**opts:sp.Popen(args,**opts)

    def fit_width(self,width):
        for b,text,short in self.labels:
            value=short if width<420 else text
            if b.get_label()!=value:b.set_label(value)

    def release_keys(self):
        if self.seat:
            self.seat.ungrab()
            self.seat=None

    def back(self):
        self.release_keys()
        self.desk.stack.set_visible_child_name('agent')
        self.desk.ui.grab_focus()

    def show(self):
        if self.group:self.group.select(self)
        self.desk.stack.set_visible_child_name('native')
        self.canvas.grab_focus()
        # With the pointer over the nested display X11 sends keys directly to
        # Xephyr. Keep this private desktop's keyboard on the GTK window while
        # the native stage is visible so Dianmo can compose before forwarding.
        win=self.desk.win.get_window()
        if win and not self.seat:
            seat=win.get_display().get_default_seat()
            if seat.grab(win,Gdk.SeatCapabilities.KEYBOARD,False,None,None,None,None)==Gdk.GrabStatus.SUCCESS:
                self.seat=seat

    def control(self,cmd):
        if self.env:self.exec(['ratpoison','-c',cmd],env=self.env)
        self.canvas.grab_focus()

    def forward(self,w,event):
        if not self.env:return False
        if event.keyval==Gdk.KEY_F8:return False
        # Xephyr receives pointer events directly. Forward host keyboard events
        # only while the canvas owns focus, preserving the hardware scan codes.
        if getattr(self,'screen',None):
            self.xt.XTestFakeKeyEvent(self.screen,event.hardware_keycode,int(event.type==Gdk.EventType.KEY_PRESS),0)
            self.xlib.XFlush(self.screen)
        return True

    def input(self,text,key=None):
        if not self.env:return
        if key:
            self.exec(['xdotool','key',{'Enter':'Return','Backspace':'BackSpace'}.get(key,key)],env=self.env)
        elif text:
            self.exec(['xdotool','type','--clearmodifiers','--delay','3','--',text],env=self.env)

    def connect_keys(self):
        import ctypes as c
        self.xlib=c.CDLL('libX11.so.6')
        self.xt=c.CDLL('libXtst.so.6')
        self.xlib.XOpenDisplay.restype=c.c_void_p
        self.xlib.XFlush.argtypes=[c.c_void_p]
        self.xt.XTestFakeKeyEvent.argtypes=[c.c_void_p,c.c_uint,c.c_int,c.c_ulong]
        self.screen=self.xlib.XOpenDisplay(self.env['DISPLAY'].encode())

    def start(self,width,height):
        display=':'+str(secrets.randbelow(29000)+1000) if self.pair else ':48'
        auth=Path(os.environ['XAUTHORITY'])
        # Use the current private authority database so GTK and the child
        # clients can authenticate independently on either display.
        cookie=secrets.token_hex(16)
        sp.run(['xauth','-f',str(auth),'source','-'],input=f'add {display} . {cookie}\n',text=True,check=True)
        server_auth=auth
        if self.pair:
            self.private=tempfile.TemporaryDirectory(dir=os.environ['XDG_RUNTIME_DIR'])
            server_auth=Path(self.private.name)/'Xauthority'
            server_auth.touch(mode=0o600)
            sp.run(['xauth','-f',str(server_auth),'source','-'],input=f'add {display} . {cookie}\n',text=True,check=True)
            self.authority=server_auth
        title='AgentOS-'+secrets.token_hex(6)
        self.server=self.exec(['Xephyr',display,'-title',title,'-screen',f'{width}x{height}',
              '-nolisten','tcp','-auth',str(server_auth),'-no-host-grab','-noreset','-resizeable','-br'],
              env=os.environ.copy())
        env=dict(os.environ,DISPLAY=display)
        for _ in range(200):
            if self.server.poll() is not None:raise RuntimeError('应用显示服务启动失败')
            p=self.exec(['xset','q'],env=env,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
            if p.wait()==0:break
            time.sleep(.15)
        else:raise RuntimeError('应用显示服务超时')
        find=self.exec(['xdotool','search','--sync','--name',title],stdout=sp.PIPE)
        try:windows=find.communicate(timeout=10)[0].splitlines()
        finally:
            if find.poll() is None:find.kill()
        if not windows:raise RuntimeError('未找到应用窗口')
        self.hostid=int(windows[0])
        GLib.idle_add(self.canvas.add_id,self.hostid)
        self.env=env
        if not self.pair:self.wm=self.exec(['ratpoison','-f','/dev/null'],env=env)
        time.sleep(.35)

    def open(self,key,path,finish):
        a=apps.item(key)
        if a['kind']!='native':raise ValueError('请选择本机应用')
        if path:
            path=workspace.inside(path)
            if not a['files'] or not path.is_file():raise ValueError('不支持该文件')
        self.starting=True
        self.show()
        self.label.set_text('正在打开 '+a['name'])
        def launch():
            window=self.canvas.get_window()
            if not window or self.canvas.get_allocated_width()<20:return True
            args=(self.canvas.get_allocated_width(),self.canvas.get_allocated_height())
            def done(error):
                self.starting=False
                if error:
                    if not self.group or self.group.active is self:self.back()
                else:
                    self.label.set_text(a['name']+'  ·  '+self.pair[1] if self.pair else 'AgentOS    ·    本机应用')
                    self.label.set_tooltip_text(self.label.get_text())
                    if not getattr(self,'screen',None):self.connect_keys()
                finish(error)
                return False
            def run():
                try:
                    with self.lock:
                        if not self.server or self.server.poll() is not None:
                            self.start(*args)
                        if self.pair:
                            # bwrap follows the lifetime of the spawning thread. Use the
                            # session's GTK thread, not this short-lived readiness worker.
                            request=Future()
                            command=instances.launch(self.pair,self.env['DISPLAY'],self.authority)
                            def spawn():
                                try:request.set_result(sp.Popen(command,stdin=sp.DEVNULL))
                                except Exception as exc:request.set_exception(exc)
                                return False
                            GLib.idle_add(spawn)
                            p=request.result()
                        else:
                            prepare_profile(key)
                            self.env['TZ']=os.environ.get('TZ','UTC')
                            p=self.exec(['/usr/bin/'+a['exe']]+([str(path)] if path else []),env=self.env,cwd=workspace.ROOT)
                        self.running[key]=p
                        if self.pair:
                            for _ in range(100):
                                if p.poll()!=None:raise RuntimeError('无法启动独立实例，请检查隔离环境')
                                probe=self.exec(['xdotool','search','--onlyvisible','--name',key],env=self.env,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
                                if probe.wait(timeout=3)==0:break
                                time.sleep(.12)
                            else:raise RuntimeError('应用窗口启动超时')
                        else:
                            time.sleep(.65)
                            if p.poll() not in (0,None):raise RuntimeError('应用启动失败，请检查依赖和内存')
                    GLib.idle_add(done,None)
                except Exception as e:GLib.idle_add(done,str(e))
            threading.Thread(target=run,daemon=True).start()
            return False
        GLib.timeout_add(120,launch)

    def close(self):
        self.release_keys()
        if getattr(self,'screen',None) and self.server and self.server.poll() is None:
            import ctypes as c
            self.xlib.XCloseDisplay(c.c_void_p(self.screen))
            self.screen=None
        if self.pair:
            for child in self.running.values():
                if child.poll() is None:child.terminate()
            if self.private:self.private.cleanup()
            if self.env:
                sp.run(['xauth','remove',self.env['DISPLAY']],stderr=sp.DEVNULL,check=False)
        for p in (self.wm,self.server):
            if p and p.poll() is None:p.terminate()

class Stages:
    """One GTK page per named display. Switching keeps each client alive."""
    def __init__(self,desk):
        self.desk=desk
        self.stack=Gtk.Stack()
        self.stack.set_homogeneous(False)
        desk.stack.add_named(self.stack,'native')
        self.stack.show()
        self.active=self.default=Stage(desk,self)
        self.named={}
        self.factory=Stage

    @property
    def server(self):return self.active.server

    def fit_width(self,width):
        for stage in (self.default,*self.named.values()):
            stage.fit_width(width)

    def select(self,stage):
        if stage is not self.active:self.active.release_keys()
        self.active=stage
        self.stack.set_visible_child(stage.box)

    def back(self):self.active.back()
    def show(self):self.active.show()
    def release_keys(self):self.active.release_keys()

    def control(self,cmd):
        if self.active.pair:raise ValueError('请按实例名称操作')
        self.active.control(cmd)

    def state(self,pair):
        stage=self.named.get(pair)
        if not stage:return 'stopped',False
        active=self.active is stage and self.desk.stack.get_visible_child_name()=='native'
        return ('starting' if stage.starting else 'running'),active

    def open(self,key,path,finish):self.default.open(key,path,finish)

    def open_instance(self,pair,finish):
        stage=self.named.get(pair)
        if stage:
            if stage.starting:raise ValueError('实例启动中')
            if stage.running[pair[0]].poll() is not None:raise ValueError('实例正在退出，请稍后重试')
            stage.show()
            finish(None)
            return
        if any(s.starting for s in self.named.values()):raise ValueError('另一实例正在启动，请稍后再试')
        if len(self.named)>=6:raise ValueError('请先关闭不用的本机实例')
        stage=self.factory(self.desk,self,pair)
        self.named[pair]=stage
        def end():
            if self.named.pop(pair,None) is not stage:return
            if self.active is stage:
                if self.desk.stack.get_visible_child_name()=='native':stage.back()
                self.select(self.default)
            stage.close()
            stage.box.destroy()
        def monitor():
            if pair not in self.named or self.named[pair] is not stage:return False
            if stage.running[pair[0]].poll() is None and stage.server.poll() is None:return True
            print('AgentOS | instance exited',pair[0],stage.running[pair[0]].poll(),stage.server.poll(),flush=True)
            end()
            return False
        def started(error):
            if error:end()
            else:GLib.timeout_add(300,monitor)
            finish(error)
        stage.open(pair[0],None,started)

    def stop(self,pair):
        stage=self.named[pair]
        if stage.starting:raise ValueError('实例启动中')
        # WM_DELETE_WINDOW lets the app offer Save/Cancel for dirty documents.
        stage.show()
        stage.control('delete')

    def close(self):
        for stage in [self.default,*self.named.values()]:stage.close()
        self.named.clear()
