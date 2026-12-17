"""Preview a single approved Android application on a dedicated runtime."""
import re,subprocess as sp,struct,base64,time
from concurrent.futures import ThreadPoolExecutor
import gi
gi.require_version('Gtk','3.0')
gi.require_version('Gdk','3.0')
gi.require_version('GdkPixbuf','2.0')
from gi.repository import Gdk,GdkPixbuf,Gtk,GLib

class LaunchError(ValueError):
    """The app has not returned an approved window yet."""

class BackExit(Exception):
    """A delivered Back left the approved activity. Do not show the next app."""

class App:
    def __init__(self,serial,package,guard=None,user=0,check=None,stream=None,check_input=None):
        if type(user) is not int or not 0<=user<=21473:raise ValueError("Android 用户无效")
        self.user=user
        self.check=check
        self.check_input=check_input
        self.stream=stream
        self.reader=None
        self.document=None
        self.layout=None
        if not re.fullmatch(r'[A-Za-z0-9][\w.:-]{0,90}',serial) or not re.fullmatch(r'[a-zA-Z]\w*(?:\.[a-zA-Z]\w*)+',package):
            raise ValueError('需要指定一个专用 Android 运行环境和应用')
        self.guard=guard
        self.serial=serial
        self.package=package
        self.size=None
        self.enabled=True
        self.back_until=0

    def authorize(self):
        if not self.enabled:raise PermissionError('授权已撤销')
        if self.guard:
            try:self.guard()
            except Exception:
                self.enabled=False
                raise PermissionError('运行环境已更改，请重新登录') from None

    def _adb(self,*args):
        self.authorize()
        p=sp.run(['adb','-s',self.serial,*map(str,args)],capture_output=True,timeout=12,stdin=sp.DEVNULL)
        if p.returncode:raise RuntimeError('Android 连接失败，请检查运行环境')
        return p.stdout

    def _focused(self):
        windows=self._adb('shell','dumpsys','window').decode(errors='replace')
        focus=[line.strip() for line in windows.splitlines() if line.strip().startswith('mCurrentFocus=')]
        if len(focus)!=1 or not re.match(r'mCurrentFocus=Window\{[0-9a-f]+ u'+str(self.user)+' '+re.escape(self.package)+'/',focus[0]):
            raise PermissionError('当前窗口不属于获准应用，已暂停显示和输入')
        return focus[0].split('{',1)[1].split()[0]

    def launch(self,text=''):
        self.back_until=0
        self.authorize()
        if self.check:self.check()
        package=self.package
        component=self._adb('shell','cmd','package','resolve-activity','--brief','--user',self.user,package).decode().strip().splitlines()
        if not component or not re.fullmatch(re.escape(package)+r'/[.a-zA-Z0-9_]+',component[-1]):
            raise ValueError('未找到该应用的启动入口')
        args=['--es','append',base64.urlsafe_b64encode(text.encode()).decode()] if text else []
        doc,self.document=self.document,None
        if doc:
            uri,mime=doc
            target=uri.replace("content://",f"content://{self.user}@",1) if self.user else uri
            args=['-a','android.intent.action.VIEW','--grant-read-uri-permission','-d',target,'-t',mime]
        out=self._adb('shell','am','start','-W','--user',self.user,'-n',component[-1],*args)
        if b'Error:' in out:raise ValueError('Android 启动失败')
        if doc:
            for attempt in range(8):
                reply=self._adb('shell','content','query','--user',self.user,'--uri',uri,'--projection','delivered')
                if reply.strip()==b'Row: 0 delivered=1':break
                time.sleep(.25)
            else:raise ValueError('未收到轻阅的读取确认，请检查书架')
        for _ in range(20):
            try:return self._focused()
            except PermissionError:
                if not self.enabled:raise
                time.sleep(.12)
        raise ValueError('应用没有进入前台，请重试')

    def frame(self):
        self._focused()
        data=self._adb('exec-out','screencap','-p')
        self._focused()
        if not data.startswith(b'\x89PNG\r\n\x1a\n') or len(data)<32 or len(data)>20000000:
            raise ValueError('无法读取 Android 画面')
        width,height=struct.unpack('>II',data[16:24])
        if min(width,height)<1 or max(width,height)>8192 or width*height>16000000:
            raise ValueError('不支持此画面尺寸')
        self.size=(width,height)
        return data

    def close_reader(self):
        if self.reader:
            reader,self.reader=self.reader,None
            reader.close()

    def capture(self):
        try:return self._capture()
        except PermissionError:
            # Focus can change a frame or two after Android receives Back.
            # Only a confirmed departure after the key was sent is navigation.
            if self.enabled and self.back_until>time.monotonic():
                try:self._focused()
                except PermissionError:
                    if self.enabled:raise BackExit() from None
            raise

    def _capture(self):
        self.authorize()
        if self.stream:
            from android_stream import Stream
            if self.reader is None:self.reader=Stream(self,self.stream)
            pic=self.reader.next()
            self.authorize()
            self.size=pic.get_width(),pic.get_height()
            return pic
        png=self.frame()
        decoder=GdkPixbuf.PixbufLoader.new_with_type('png')
        try:decoder.write(png)
        finally:decoder.close()
        return decoder.get_pixbuf()

    def gesture(self,action,args,active):
        if action not in ('down','move','up','cancel','wheel') or len(args)!=(4 if action=='wheel' else 2):
            raise ValueError('不支持此手势')
        if not self.reader or not self.size or any(type(v)!=int or not 0<=v<n for v,n in zip(args,self.size)):
            raise ValueError('操作超出了应用范围')
        self.authorize()
        if self.check_input:self.check_input(self.reader)
        elif self.check:self.check()
        self.authorize()
        if active():self.reader.motion(action,*args)

    def input(self,action,*points):
        if action not in ('tap','swipe','back') or len(points)!={'tap':2,'swipe':4,'back':0}[action]:
            raise ValueError('不支持此操作')
        if not self.size or any(type(v)!=int or not 0<=v<self.size[i%2] for i,v in enumerate(points)):
            raise ValueError('请先刷新画面并在应用范围内操作')
        self.authorize()
        if self.reader and self.check_input:self.check_input(self.reader)
        elif self.check:self.check()
        self.authorize()
        if self.reader and action=='tap':return self.reader.tap(*points)
        self._focused()
        if action=='back':
            self._adb('shell','input','keyevent','BACK')
            self.back_until=time.monotonic()+1
            return
        if action=='swipe':return self._adb('shell','input','swipe',*points,320)
        return self._adb('shell','input','tap',*points)

class FrameImage(Gtk.Image):
    # The previous frame must not set the minimum size after rotating or shrinking.
    def do_get_preferred_width(self):return 1,1
    def do_get_preferred_height(self):return 1,1

class View:
    """Render the app as a child of the existing AgentOS desktop stack."""
    def __init__(self,desk,app,title):
        self.desk,self.app=desk,app
        self.work=ThreadPoolExecutor(max_workers=1)
        self.events=ThreadPoolExecutor(max_workers=1)
        self.epoch=0
        self.frame=None
        self.viewport=None
        self.origin=self.contact=self.last_point=None
        self.pending=[]
        self.timer=None
        self.delivering=False
        self.ready=False
        self.callback=None
        self.cancel_prepare=None
        self.stats=None
        self.idle=0
        self.quiet_moves=0
        self.motion_until=0
        self.closed=False
        self.box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.requested=self.resizing=self.resize_timer=None
        from android_toolbar import Toolbar,style
        style(self.box,'androidview')
        self.tools=Toolbar(self,title)
        self.bar=self.tools.bar
        self.box.pack_start(self.bar,False,False,0)
        if hasattr(desk,'win'):
            hook=desk.win.connect('key-press-event',self.tools.key)
            self.box.connect('destroy',lambda *_:desk.win.disconnect(hook) if desk.win.handler_is_connected(hook) else None)
        self.overlay=Gtk.Overlay()
        self.surface=Gtk.EventBox()
        self.image=FrameImage()
        self.overlay.add(Gtk.Box())
        self.surface.add(self.image)
        self.overlay.add_overlay(self.surface)
        self.box.pack_start(self.overlay,True,True,0)
        mask=Gdk.EventMask
        self.surface.add_events(mask.BUTTON_PRESS_MASK|mask.BUTTON_RELEASE_MASK|mask.BUTTON1_MOTION_MASK|
                                mask.TOUCH_MASK|mask.SCROLL_MASK|mask.SMOOTH_SCROLL_MASK)
        self.surface.connect('motion-notify-event',self.motion)
        self.surface.connect('touch-event',self.touch)
        self.surface.connect('grab-broken-event',self.cancel_drag)
        self.surface.connect('scroll-event',self.wheel)
        self.surface.connect('button-press-event',self.press)
        self.surface.connect('button-release-event',self.release)
        self.overlay.connect('size-allocate',self.allocate)
        self.state=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=10)
        self.state.set_halign(Gtk.Align.CENTER)
        self.state.set_valign(Gtk.Align.CENTER)
        self.spinner=Gtk.Spinner()
        self.spinner.set_size_request(26,26)
        self.spinner.set_halign(Gtk.Align.CENTER)
        self.state.add(self.spinner)
        self.heading=style(Gtk.Label(),'state-title')
        self.state.add(self.heading)
        self.message=style(Gtk.Label(),'detail')
        self.message.set_line_wrap(True)
        self.message.set_max_width_chars(38)
        self.message.set_margin_start(20)
        self.message.set_margin_end(20)
        self.message.set_justify(Gtk.Justification.CENTER)
        self.state.add(self.message)
        self.retry=style(Gtk.Button(label='重新打开应用'),'retry')
        self.retry.set_halign(Gtk.Align.CENTER)
        self.retry.set_margin_top(8)
        self.retry.connect('clicked',lambda _:self.open() if self.app.enabled and not self.ready else None)
        self.state.add(self.retry)
        self.cancel=style(Gtk.Button(label='取消打开'),'cancel-open')
        self.cancel.set_halign(Gtk.Align.CENTER)
        self.cancel.set_margin_top(8)
        self.cancel.connect('clicked',lambda _:self.chat() if self.cancel_prepare else None)
        self.state.add(self.cancel)
        self.overlay.add_overlay(self.state)
        self.state.show_all()
        self.state.set_no_show_all(True)
        self.state.hide()
        self.box.show_all()
        desk.stack.add_named(self.box,'android')
        self.box.connect('unmap',lambda *_:self.pause())

    def notice(self,text,error=False):
        self.tools.enabled(False)
        self.cancel.hide()
        self.heading.set_text('应用画面已暂停' if self.app.enabled else '连接已失效')
        if isinstance(text,LaunchError) and self.app.enabled:
            self.heading.set_text('应用还没打开')
        self.heading.set_visible(error)
        self.spinner.set_visible(not error)
        if error:self.spinner.stop()
        else:self.spinner.start()
        if isinstance(text,PermissionError) and self.app.enabled:
            text='请重新打开应用，确认当前窗口。'
        elif isinstance(text,Exception) and not isinstance(text,(ValueError,RuntimeError,PermissionError)):
            text='暂时无法连接应用，请稍后再试。'
        self.message.set_text(str(text))
        self.message.show()
        self.retry.set_visible(error and self.app.enabled)
        self.state.show()

    def present(self):
        if self.desk.stack.get_visible_child_name()=='native':self.desk.stage.back()
        self.desk.hide_browser()
        self.desk.stack.set_visible_child_name('android')
        self.desk.status.place.set_text('Android')

    def prepare(self,cold,cancel):
        # Show the destination immediately while the service boots. No app
        # content, user text or input is handed off until preparation succeeds.
        self.present()
        self.cancel_prepare=cancel
        self.notice('可能需要几分钟。回到对话将取消本次打开。' if cold else '正在核对当前账户的应用。')
        self.heading.set_text('正在启动 Android' if cold else '正在准备'+self.tools.title.get_text())
        self.heading.show()
        self.cancel.show()
        self.cancel.get_accessible().set_description('取消打开并返回对话，不会发送草稿')
        self.cancel.grab_focus()

    def end_prepare(self,cancelled=False):
        cancel,self.cancel_prepare=self.cancel_prepare,None
        self.cancel.hide()
        if cancelled and cancel:cancel()

    def chat(self):
        manager=getattr(self.desk,'android',None)
        if manager and manager.view is self:manager.hide(remember=True)
        else:self.hide()
        self.desk.status.dispatch('panel','agent')

    def reconnect(self):
        if not self.ready or not self.app.enabled:return
        self.pause()
        self.notice('正在重新连接画面…')
        def verify():
            self.app.authorize()
            if self.app.check:self.app.check()
            self.app._focused()
        self.fetch(verify)

    def report(self,error=None):
        callback,self.callback=self.callback,None
        if callback:callback(error)

    def target(self):
        stack=self.desk.stack
        return (max(1,stack.get_allocated_width()),
                max(1,stack.get_allocated_height()-self.bar.get_preferred_height()[0]))

    def allocate(self,*_):
        self.render()
        self.schedule_layout()

    def schedule_layout(self):
        if not self.app.layout or not self.ready:return
        target=self.target()
        if self.resizing==target:return
        if self.resize_timer:GLib.source_remove(self.resize_timer)
        self.resizing=self.resize_timer=None
        if target!=self.requested:
            self.resizing=target
            self.resize_timer=GLib.timeout_add(115,self.reflow,target)

    def reflow(self,target):
        self.resize_timer=self.resizing=None
        if (not self.ready or not self.app.enabled or not self.box.get_mapped()
            or self.desk.stack.get_visible_child_name()!='android'
            or self.requested==target or self.target()!=target):return False
        # Retain the verified display process and last frame during reflow.
        # Drain any active pointer cancellation before changing coordinates.
        self.cancel_drag()
        if self.pending or self.delivering:
            self.schedule_layout()
            return False
        if self.timer:GLib.source_remove(self.timer)
        self.timer=None
        self.ready=False
        self.tools.enabled(False)
        self.epoch+=1
        self.configure()
        return False

    def configure(self,launch=None):
        if not self.app.layout:return self.fetch(launch)
        self.requested=target=self.target()
        tag=self.epoch
        self.fetch(lambda:self.app.layout.configure(self.app,target,lambda:tag==self.epoch,launch))

    def pause(self):
        if self.resize_timer:GLib.source_remove(self.resize_timer)
        self.resize_timer=self.resizing=None
        self.tools.enabled(False)
        self.app.back_until=0
        self.spinner.stop()
        self.state.hide()
        self.end_prepare(cancelled=True)
        self.report('窗口已关闭或隐藏')
        self.epoch+=1
        self.ready=False
        if self.timer:GLib.source_remove(self.timer)
        self.timer=None
        self.pending.clear()
        self.delivering=False
        self.contact=self.origin=self.viewport=self.frame=self.drawn=None
        self.image.clear()
        self.stats=None
        self.idle=self.quiet_moves=self.motion_until=0
        if not self.closed:
            # Drain both workers before releasing a reader or starting a new epoch.
            barrier=self.events.submit(lambda:None)
            def stop():
                barrier.result()
                self.app.close_reader()
            self.work.submit(stop)

    def hide(self):
        self.end_prepare(cancelled=True)
        self.desk.stack.set_visible_child_name('agent')
        self.desk.ui.grab_focus()
        self.desk.status.location()

    def open(self,text='',callback=None,*,resume=None):
        if not self.app.enabled:raise PermissionError('授权已撤销')
        self.pause()
        self.present()
        self.notice(('正在返回' if resume else '正在打开')+self.tools.title.get_text()+'…')
        self.callback=callback
        if resume:self.fetch(resume,check_window=True)
        else:self.configure(lambda:self.app.launch(text))

    def record_display(self,pic):
        # Count completed frame requests on the UI thread before issuing the next one.
        # No new capture, activity names, file paths or pixel data in status replies.
        reader=self.app.reader
        if reader is None:path='png'
        elif reader.shared is None:path='compressed'
        else:path='shared-direct' if reader.direct else 'shared-bitmap'
        if self.stats is None:self.stats=dict(captures=0,reused=0,changed=0)
        self.stats['path']=path
        self.stats['reused' if reader and reader.last_skipped else 'captures']+=1
        if pic is not self.frame:self.stats['changed']+=1

    def separate_input(self):
        return getattr(self.app.reader,'controls',None) is not None

    def frame_delay(self):
        if not self.app.stream:return 240
        if getattr(getattr(self.app,'reader',None),'last_skipped',False) is True:
            if self.motion_until>time.monotonic():return 10 if self.contact is not None else 4
            if self.idle<4:return 7
        if self.idle>=3 and self.motion_until>time.monotonic():
            # Some views wait for UP before changing content. Keep sending every
            # gesture but avoid recapturing the same buffer for every finger position.
            if self.quiet_moves>=3:return 38
            if self.contact is None:return 1
        return 1 if self.idle<4 else 32 if self.idle<9 else 180

    def dispatch(self):
        if self.delivering or not self.pending:return
        self.delivering=True
        tag=self.epoch
        batch,self.pending=self.pending,[]
        def send():
            for kind,args in batch:
                if tag!=self.epoch:return
                self.app.gesture(kind,args,lambda:tag==self.epoch)
        def done(future):
            if tag!=self.epoch:return False
            self.delivering=False
            try:future.result()
            except Exception as error:
                self.pause()
                self.notice(error,True)
                return False
            self.dispatch()
            return False
        self.events.submit(send).add_done_callback(lambda f:GLib.idle_add(done,f))

    def fetch(self,action=None,*,check_window=False):
        tag=self.epoch
        parallel=self.separate_input()
        batch=[]
        if not parallel:
            batch,self.pending=self.pending,[]
            self.delivering=bool(batch)
        def read():
            if tag!=self.epoch:return
            window=action() if action else None
            for kind,args in batch:
                if tag!=self.epoch:return
                self.app.gesture(kind,args,lambda:tag==self.epoch)
            if tag!=self.epoch:return
            pic=self.app.capture()
            # A new activity can own the same package while the reader starts.
            if check_window and self.app._focused()!=window:
                raise PermissionError('上次的窗口已变化')
            return pic
        def show(future):
            if tag!=self.epoch:return False
            try:
                if not parallel:self.delivering=False
                pic=future.result()
                self.app.authorize()
                if pic is not self.frame:
                    self.quiet_moves=self.motion_until=0
                unchanged=pic is self.frame and not action and not batch
                self.idle=self.idle+1 if unchanged and (not self.delivering or self.quiet_moves>=3) else 0
                # A shared frame has already been snapshotted. During motion start the
                # next capture while GTK scales this one, never queue a second request.
                advance=pic is not self.frame and self.app.reader and self.app.reader.shared is not None
                self.record_display(pic)
                self.frame=pic
                pipelined=bool((self.pending or advance) and self.ready and self.app.stream)
                if pipelined:self.fetch()
                self.render()
                entering=not self.ready
                self.ready=True
                if entering:
                    self.spinner.stop()
                    self.state.hide()
                    self.message.hide()
                    self.tools.enabled(True)
                    self.schedule_layout()
                self.report()
                delay=self.frame_delay()
                if tag!=self.epoch or pipelined:return False
                if self.pending:self.fetch()
                else:self.timer=GLib.timeout_add(delay,again)
            except BackExit:
                self.hide()
            except Exception as error:
                self.report(str(error))
                if tag==self.epoch:
                    self.pause()
                    self.notice(error,True)
            return False
        def again():
            if tag==self.epoch:
                self.timer=None
                self.fetch()
            return False
        self.work.submit(read).add_done_callback(lambda f:GLib.idle_add(show,f))

    def render(self):
        if not self.frame:return
        w,h=self.overlay.get_allocated_width(),self.overlay.get_allocated_height()
        pw,ph=self.frame.get_width(),self.frame.get_height()
        if min(w,h)<2:return
        scale=min(w/pw,h/ph)
        dw,dh=max(1,int(pw*scale)),max(1,int(ph*scale))
        bounds=((w-dw)//2,(h-dh)//2,dw,dh,pw,ph)
        if self.viewport==bounds and self.drawn is self.frame:return
        if self.viewport and self.viewport!=bounds:self.cancel_drag()
        self.viewport=bounds
        self.drawn=self.frame
        self.image.set_from_pixbuf(self.frame if (dw,dh)==(pw,ph) else
                                   self.frame.scale_simple(dw,dh,GdkPixbuf.InterpType.BILINEAR))

    def point(self,event):
        if not self.ready or not self.viewport:return
        x,y,w,h,pw,ph=self.viewport
        if x<=event.x<x+w and y<=event.y<y+h:
            return int((event.x-x)*pw/w),int((event.y-y)*ph/h)

    def queue_input(self,action,*args):
        if not self.ready or not self.app.enabled:return
        # Keep the newest position, never enqueue a long backlog of historical positions.
        if self.pending and self.pending[-1][0]==action and action in ('move','wheel'):
            _,old=self.pending.pop()
            if action=='wheel':
                steps=tuple(max(-8000,min(8000,a+b)) for a,b in zip(old[2:],args[2:]))
                if not any(steps):return
                args=(*args[:2],*steps)
        if len(self.pending)>=16:
            self.pause()
            self.notice('操作过于频繁，请稍后重新打开。',True)
            return
        self.pending.append((action,args))
        if self.separate_input():
            now=time.monotonic()
            if action=='move' and self.motion_until>now:
                self.quiet_moves=min(3,self.quiet_moves+1)
            else:self.quiet_moves=int(action=='move')
            self.motion_until=now+.10 if action in ('move','up') else 0
            self.dispatch()
            if self.quiet_moves>=3 and self.idle>=3:return
            if self.quiet_moves<3:self.idle=0
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer=None
            self.fetch()

    def begin(self,source,event):
        if self.contact is not None:return
        pos=self.point(event)
        if pos:
            self.contact=source
            self.origin=pos
            self.last_point=pos
            if self.app.stream:self.queue_input('down',*pos)

    def drag(self,source,event):
        if source!=self.contact or not self.origin:return
        pos=self.point(event)
        if not pos:return self.cancel_drag()
        if pos!=self.last_point and self.app.stream:self.queue_input('move',*pos)
        self.last_point=pos

    def end(self,source,event):
        if source!=self.contact or not self.origin:return
        end=self.point(event)
        if not end:return self.cancel_drag()
        start=self.origin
        self.origin=self.contact=None
        if self.app.stream:
            if end!=self.last_point:self.queue_input('move',*end)
            self.queue_input('up',*end)
        elif max(abs(a-b) for a,b in zip(start,end))<12:self.send('tap',*end)
        else:self.send('swipe',*start,*end)

    def cancel_drag(self,*_):
        if self.origin and self.app.stream:self.queue_input('cancel',*self.last_point)
        self.origin=self.contact=None
        return False

    def press(self,widget,event):
        if event.button==1:self.begin('mouse',event)

    def motion(self,widget,event):
        if self.contact=='mouse':
            if not event.state&Gdk.ModifierType.BUTTON1_MASK:return self.cancel_drag()
            self.drag('mouse',event)

    def release(self,widget,event):
        if event.button==1:self.end('mouse',event)

    def touch(self,widget,event):
        source=('touch',event.sequence)
        if event.type==Gdk.EventType.TOUCH_BEGIN:self.begin(source,event)
        elif event.type==Gdk.EventType.TOUCH_UPDATE:self.drag(source,event)
        elif event.type==Gdk.EventType.TOUCH_END:self.end(source,event)
        elif event.type==Gdk.EventType.TOUCH_CANCEL and self.contact==source:self.cancel_drag()
        return True

    def wheel(self,widget,event):
        if not self.app.stream or self.contact is not None:return False
        pos=self.point(event)
        if not pos:return False
        directions=Gdk.ScrollDirection
        if event.direction==directions.SMOOTH:
            dx,dy=event.delta_x,event.delta_y
        else:
            dx,dy={directions.UP:(0,-1),directions.DOWN:(0,1),
                   directions.LEFT:(-1,0),directions.RIGHT:(1,0)}.get(event.direction,(0,0))
        steps=tuple(round(1000*max(-8,min(8,d))) for d in (dx,dy))
        if any(steps):self.queue_input('wheel',*pos,*steps)
        return True

    def send(self,action,*points):
        if not self.ready or not self.app.enabled:return
        if self.contact is not None or self.pending or self.delivering:return
        if self.timer:GLib.source_remove(self.timer)
        self.timer=None
        self.ready=False
        self.tools.enabled(False)
        self.epoch+=1
        self.fetch(lambda:self.app.input(action,*points))

    def close(self):
        if self.closed:return
        self.app.enabled=False
        self.pause()
        self.closed=True
        self.drawn=None
        if self.desk.stack.get_visible_child_name()=='android':self.hide()
        self.box.destroy()
        self.events.shutdown(wait=False)
        self.work.shutdown(wait=False)
