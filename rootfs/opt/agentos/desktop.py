#!/usr/bin/python3
"""One full-screen TokenCode session with an independent, unprivileged web pane."""
import base64
import concurrent.futures
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import threading
from urllib.parse import urlsplit

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gtk, WebKit2 as Web, GLib, Gdk
import workspace as ws
import services
import android_control,localtime_config
import dianmo,apps,native,instances,controls,status,hwprofile as device

HERE = Path(__file__).resolve().parent
POOL = concurrent.futures.ThreadPoolExecutor(max_workers=3)
SOCKET = Path(os.environ['XDG_RUNTIME_DIR']) / 'agentos.sock'

def web_url(url):
    try:
        addr=urlsplit(url)
        return (addr.scheme in ('http','https') and bool(addr.hostname) and not addr.username
                and addr.password is None and not any(c.isspace() for c in addr.netloc)
                and (addr.port is None or addr.port>0))
    except (ValueError,TypeError):return False

def webview(context):
    view = Web.WebView.new_with_context(context)
    settings = view.get_settings()
    if os.environ.get('AGENTOS_GRAPHICS')!='driver':
        settings.set_hardware_acceleration_policy(Web.HardwareAccelerationPolicy.NEVER)
    settings.set_media_playback_requires_user_gesture(False)
    settings.set_enable_webaudio(True)
    return view

class Desktop:
    exit_code = 0
    browser = None
    def __init__(self, address):
        self.origin = address.split('/?')[0]
        self.nonce = secrets.token_urlsafe(24)
        localtime_config.apply(localtime_config.current())
        self.win = Gtk.Window(title="AgentOS")
        self.win.connect("destroy", Gtk.main_quit)
        self.win.set_decorated(False)
        display=self.win.get_display()
        screen=(display.get_primary_monitor() or display.get_monitor(0)).get_geometry()
        self.monitor_timer=0
        for signal in ('size-changed','monitors-changed'):
            self.win.get_screen().connect(signal,self.monitor_change)
        self.win.set_default_size(screen.width, screen.height)
        self.win.move(screen.x,screen.y)
        self.pane = Gtk.Paned.new(Gtk.Orientation.HORIZONTAL)
        container=dianmo.box(True,0)
        self.win.add(container)
        self.stack=Gtk.Stack()
        self.stack.set_homogeneous(False)
        self.stack.add_named(self.pane,'agent')
        # Make the agent page eligible before the nested application stack is shown.
        self.pane.show()
        container.pack_start(self.stack,True,True,0)
        self.views={}
        self.current=''
        self.pending_source=None
        self.jobs={}
        from web_search import Briefs
        self.briefs=Briefs()
        GLib.timeout_add_seconds(15,self.briefs.expire)
        self.stage=native.Stages(self)
        self.instances=instances.Manager(self)
        self.android=android_control.Manager(self)
        self.keyboard=dianmo.Keyboard(self.win,container)
        self.ui = webview(Web.WebContext.new_ephemeral())
        self.keyboard.watch(self.ui)
        self.keyboard.draft_status=self.voice_composing
        self.ui.connect("button-press-event",self.focus_chat)
        self.ui.connect("touch-event",self.focus_chat)
        if os.getenv("AGENTOS_TEST"):
            self.ui.get_settings().set_enable_write_console_messages_to_stdout(True)
        self.ui.connect("load-changed", self.loaded)
        self.ui.connect("web-process-terminated", self.crash)
        self.ui.connect("decide-policy", self.policy)
        self.ui.connect("create", self.popup)
        self.pane.pack1(self.ui, True, True)
        manager = self.ui.get_user_content_manager()
        manager.register_script_message_handler("agentos")
        manager.connect("script-message-received::agentos", self.incoming)
        frames = Web.UserContentInjectedFrames.TOP_FRAME
        script = (HERE/'desk.js').read_text()
        script = script.replace('__ASSISTANT_JS__',(HERE/'assistant.js').read_text())
        script = script.replace('__DESKTOP_CODE__',(HERE/'shell.js').read_text().replace('__DEVICE_JS__',(HERE/'device_center.js').read_text())+'\n'+(HERE/'controls.js').read_text())
        script = script.replace('__EXPENSE_JS__',(HERE/'expense_ui.js').read_text())
        script = script.replace('__MEDIA_JS__',(HERE/'media_ui.js').read_text())
        script = script.replace('__PI_DESKTOP_JS__',(HERE/'pi_desktop.js').read_text())
        script = script.replace('__WEB_SEARCH_JS__',(HERE/'web_search.js').read_text())
        script = script.replace('__COMPARISON_JS__',(HERE/'comparison.js').read_text())
        script = script.replace('__TOOLS_JS__',(HERE/'tools.js').read_text())
        script = script.replace('__ICONS_JS__',(HERE/'icons.js').read_text()).replace('__APPS_JS__',(HERE/'store.js').read_text())
        for asset in ('companion','companion-small','mark','mark-dark','mark-small','mark-small-dark','horizontal','horizontal-dark','app'):
            data = base64.b64encode((HERE/(asset+'.svg')).read_bytes()).decode()
            if asset=='companion-small':small_face=data
            script = script.replace('__'+asset.upper().replace('-','_')+'__',data)
        script = script.replace('__APP_CATALOG__',json.dumps(list(apps.ITEMS.values()))).replace('__WALLPAPER__',(HERE/'horizon.svg').read_bytes().hex()).replace("__BRIDGE__",self.nonce).replace("__WORK__",json.dumps(str(ws.ROOT)))
        script = 'if (location.origin === ' + json.dumps(self.origin) + ') { ' + script + ' }'
        manager.add_script(Web.UserScript.new(script, frames, Web.UserScriptInjectionTime.START, None,None))
        manager.add_style_sheet(Web.UserStyleSheet.new((HERE/'desk.css').read_text().replace('__COMPANION_SMALL__',small_face).replace('__TIDE__',base64.b64encode((HERE/'tide.svg').read_bytes()).decode()),frames,Web.UserStyleLevel.AUTHOR,None,None))
        self.reading_host=False
        self.status=status.Status(self)
        container.pack_start(self.status.bar,False,False,0)
        container.reorder_child(self.status.bar,0)
        self.web_layout=None
        self.win.connect('size-allocate',self.reflow)
        self.win.show_all()
        self.stack.set_visible_child_name("agent")
        self.win.fullscreen()
        self.win.present()
        self.ui.grab_focus()
        self.ui.load_uri(address)
        threading.Thread(target=self.control,daemon=True).start()

    def crash(self, view, reason):
        print('AgentOS | view terminated',reason,flush=True)
        if view is self.ui:
            self.exit_code=1
            Gtk.main_quit()

    def refresh_compute(self,bar):
        # This status read must never wake a sleeping model or probe the GPU.
        state=globals().get('session')
        if not state:return
        host=state.host
        if host is None:
            if state.loading:bar.model_status({'loading':True})
            elif state.chat is None:bar.model_status(None)
            elif state.chat.poll() is not None:bar.model_status({'stopped':True})
            else:bar.model_status(state.compute)
            return
        if self.reading_host:return
        self.reading_host=True
        def apply(result):
            self.reading_host=False
            if not bar.disposed and state.host is host and not state.abort.is_set():
                bar.model_status(result,True)
            return False
        def fetch():
            try:result=host.call('state')['chat']
            except (KeyError,TypeError,ValueError,OSError):result={'disconnected':True}
            GLib.idle_add(apply,result)
        POOL.submit(fetch)

    def set_proxy(self,addr):
        for browser,_ in self.views.values():
            ctx=browser.get_context()
            settings=Web.NetworkProxySettings.new(addr,['localhost','127.0.0.1','10.0.2.2','::1']) if addr else None
            ctx.set_network_proxy_settings(Web.NetworkProxyMode.CUSTOM if addr else Web.NetworkProxyMode.NO_PROXY,settings)
        return False

    def voice_composing(self,pending):
        script="window.dispatchEvent(new CustomEvent('agentos-preedit',{detail:"+json.dumps(pending)+"}))"
        self.ui.evaluate_javascript(script,-1,None,None,None)

    def send(self, kind, obj):
        code = 'window.AgentOS?.receive('+json.dumps(kind)+','+json.dumps(obj)+');'
        self.ui.evaluate_javascript(code,-1,None,None,None)
        return False

    def loaded(self, web, event):
        if event == Web.LoadEvent.FINISHED:
            print("AgentOS | TokenCode loaded", flush=True)

    def popup(self, web, action):
        url=action.get_request().get_uri()
        if web_url(url):
            self.browse(url)
        return None

    def policy(self, web, decision, kind):
        if kind != Web.PolicyDecisionType.NAVIGATION_ACTION:
            return False
        action=decision.get_navigation_action()
        url=action.get_request().get_uri()
        if url.startswith(self.origin+'/') or url=='about:blank':
            return False
        decision.ignore()
        if web_url(url):
            self.browse(url)
        return True

    def monitor_change(self,*_):
        # There is no separate window manager to resize this fullscreen X11 window.
        # Wait for the complete RandR notification burst before binding the new geometry.
        if self.monitor_timer:GLib.source_remove(self.monitor_timer)
        self.monitor_timer=GLib.timeout_add(120,self.sync_monitor)

    def sync_monitor(self):
        self.monitor_timer=0
        display=self.win.get_display()
        if not display.get_n_monitors():return False
        rect=(display.get_primary_monitor() or display.get_monitor(0)).get_geometry()
        if rect.width<=0 or rect.height<=0:return False
        self.fit_monitor(rect)
        return False

    def fit_monitor(self,rect):
        # The wide keyboard can itself impose a minimum window width.
        self.keyboard.fit_width(rect.width)
        self.stage.fit_width(rect.width)
        self.win.set_default_size(rect.width,rect.height)
        self.win.move(rect.x,rect.y)
        self.win.resize(rect.width,rect.height)

    def reflow(self,win,alloc):
        # GTK ignores resize requests made during allocation. Apply the final viewport on idle.
        if not getattr(self,'reflow_pending',False):
            self.reflow_pending=True
            GLib.idle_add(self.finish_reflow)

    def finish_reflow(self):
        self.reflow_pending=False
        if self.browser and self.sheet.get_visible():
            self.layout_browser(self.win.get_allocated_width(),self.win.get_allocated_height())
        return False

    def layout_browser(self,width,height):
        layout=device.layout(width,height)
        if not layout:return
        single=layout['workspace']=='single'
        # Keep both WebViews alive. Hiding the chat gives the browser the full phone viewport.
        if self.web_layout!=layout['workspace']:
            self.web_layout=layout['workspace']
            self.ui.set_visible(not single)
            if not single:
                # GtkPaned can carry the previous single-column allocation into its first split.
                self.pane.set_position(-1)
                GLib.timeout_add(30,self.balance_browser)
        self.status.location()

    def focus_chat(self,view,event):
        if self.web_layout=='split' and event.type in (Gdk.EventType.BUTTON_PRESS,Gdk.EventType.TOUCH_BEGIN):
            if self.win.get_focus() is not view:view.grab_focus()
        return False

    def balance_browser(self):
        if self.web_layout=='split':
            self.pane.set_position(round(self.pane.get_allocated_width()*.42))
        return False

    def resume_browser(self):
        if not self.browser:raise ValueError('当前没有打开的网页')
        if self.stack.get_visible_child_name()=='native':self.stage.back()
        if self.stack.get_visible_child_name()=='android':self.android.hide(remember=True)
        self.sheet.show_all()
        self.layout_browser(self.win.get_allocated_width(),self.win.get_allocated_height())
        self.browser.grab_focus()

    def browser_state(self):
        if not self.browser:return 'closed'
        if not self.sheet.get_visible():return 'hidden'
        return self.web_layout

    def browse(self, url, key=''):
        if not web_url(url) or url.startswith(self.origin+'/'):
            raise ValueError("请输入网页地址")
        if key!=self.current and self.browser is not None:
            self.hide_browser()
            self.pane.remove(self.sheet)
            self.browser=None
            self.status.location()
        self.current=key
        if not self.browser:
            if key not in self.views:self.create_browser()
            self.browser,self.sheet=self.views[key]
            self.pane.pack2(self.sheet,True,True)
        self.resume_browser()
        if not key or not self.browser.get_uri() or url!=apps.item(key[0] if isinstance(key,tuple) else key)['url']:
            self.browser.load_uri(url)

    def hide_browser(self):
        if not self.browser:return
        self.web_layout=None
        self.sheet.hide()
        self.ui.show()
        self.status.location()
        self.ui.grab_focus()

    def create_browser(self):
        # Browsing has its own cookie jar and no AgentOS message handler.
        key=self.current
        named=isinstance(key,tuple)
        appid=key[0] if named else key
        if key:
            home=instances.folder(key)/'home' if named else apps.profile(key)
            home.mkdir(mode=0o700,parents=True,exist_ok=True)
            data=Web.WebsiteDataManager(base_data_directory=str(home/'data'),base_cache_directory=str(home/'cache'))
            ctx=Web.WebContext.new_with_website_data_manager(data)
            ctx.get_cookie_manager().set_persistent_storage(str(home/'cookies.db'),Web.CookiePersistentStorage.SQLITE)
        else:ctx=Web.WebContext.new()
        self.browser=webview(ctx)
        self.keyboard.watch(self.browser)
        from web_toolbar import Toolbar
        self.sheet=Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        def allowed(addr):return web_url(addr) and not addr.startswith(self.origin+'/')
        self.sheet.tools=Toolbar(self,self.sheet,self.browser,key,apps.item(appid)['url'] if key else None,allowed)
        def popup(w,action):
            uri=action.get_request().get_uri()
            if allowed(uri):w.load_uri(uri)
            return None
        self.browser.connect("create",popup)
        def check(w,decision,kind):
            if kind == Web.PolicyDecisionType.NAVIGATION_ACTION:
                addr=decision.get_navigation_action().get_request().get_uri()
                if not allowed(addr):
                    decision.ignore()
                    return True
            return False
        self.browser.connect('decide-policy',check)
        self.browser.connect('close',lambda *_:self.close_view(key))
        self.views[key]=(self.browser,self.sheet)
        self.set_proxy(os.environ.get('https_proxy',''))

    def close_view(self,key):
        if key not in self.views:return
        if key==self.current:
            self.hide_browser()
            self.pane.remove(self.sheet)
            self.browser=None
            self.current=''
            self.status.location()
            self.ui.grab_focus()
        browser,sheet=self.views.pop(key)
        browser.stop_loading()
        sheet.destroy()

    def open_app(self,d,finish):
        key=d['key'];a=apps.item(key)
        if a['kind']=='web':
            if not apps.shortcut(key).is_file():raise ValueError('请先添加网页应用')
            self.browse(apps.target(key,d.get('query','')),key)
            finish(None)
        else:
            if key not in apps.version_map():raise ValueError('请先安装应用')
            self.stage.open(key,d.get('path'),finish)

    def incoming(self, manager, result):
        data = json.loads(result.get_js_value().to_string())
        if data.get('secret') != self.nonce:
            return
        op,d,seq = data['op'], data['args'], data['id']
        def finish(future):
            try:
                reply = {'id':seq,'data':future.result()}
                if op=='state':
                    reply['data']['acceleration'].setdefault('inUse',bool(getattr(session.chat,'count',0)))
                if op=='network': GLib.idle_add(self.set_proxy,reply['data'])
                if op in ('network','systemProxy') or op=='hardware' and d.get('action')=='probe':
                    GLib.idle_add(self.status.refresh_network)
                if op=='hardware' and d.get('action') in ('level','select','mute'):
                    GLib.idle_add(self.status.output.refresh)
            except Exception as exc:
                reply = {'id':seq,'error':str(exc)}
            GLib.idle_add(self.send,'result',reply)
        if op in ('localTime','setZone'):
            try:
                if op=='setZone':
                    value=localtime_config.change(d['zone'])
                    self.status.tick()
                else:
                    value=localtime_config.report(d.get('zone'))
                    if d.get('choices'):value['choices']=localtime_config.choices()
                self.send('result',dict(id=seq,data=value))
            except Exception as error:self.send('result',dict(id=seq,error=str(error)))
            return
        if op=='indicators':
            self.status.update(d)
            self.send('result',{'id':seq})
            return
        if op in ('androidList','androidAction','androidSession','androidStatus'):
            self.android.invoke(op,d,lambda error,value:self.send('result',dict(id=seq,error=error,data=value)))
            return
        if op in ('instance','instanceOpen'):
            def completed(error,info):
                self.send('result',dict(id=seq,error=error,data=info))
            if op=='instanceOpen':d=dict(d,action='open')
            self.instances.invoke(d,completed,user=op=='instance')
            return
        if op=='appOpen':
            def complete(error):
                self.send('result',{'id':seq,'error':error,'data':True})
            try:self.open_app(d,complete)
            except Exception as exc:complete(str(exc))
            return
        if op=='appResume':
            if self.stage.default.server and self.stage.default.server.poll() is None:self.stage.default.show()
            else:self.send('shopError','尚未运行本机应用')
            self.send('result',{'id':seq})
            return
        if op=='device':
            try:
                action=d['name']
                value=d.get('value')
                k=self.keyboard
                if action=='panel' and value=='center' and not self.status.pop.get_visible():
                    self.status.show_panel()
                if action=='language':
                    if k.secure or value not in dianmo.LAYOUTS:raise ValueError('不能切换键盘')
                    k.choose(value)
                if action=='keyboard':
                    if value=='show':k.show()
                    elif k.opened or k.menu:k.toggle()
                if action=='browser':
                    if value=='resume':
                        if isinstance(self.current,tuple):raise ValueError('请按实例名称切换')
                        self.resume_browser()
                    elif value=='hide':self.hide_browser()
                    else:
                        if not self.browser or isinstance(self.current,tuple):
                            raise ValueError('请在普通网页中操作')
                        self.sheet.tools.confirm(value,lambda error,result:self.send('result',dict(id=seq,error=error,data=result)))
                        return
                if action=='native':
                    if value=='back':self.stage.back()
                    else:
                        if self.stage.active.pair:raise ValueError('请按实例名称操作')
                        if not self.stage.server or self.stage.server.poll() is not None:raise ValueError('尚未运行本机应用')
                        self.stage.show()
                        if value in ('next','close'):self.stage.control('next' if value=='next' else 'delete')
                result={'keyboard':k.opened,'language':k.ctrl.code,'window':self.stack.get_visible_child_name()}
                if action in ('state','browser'):
                    result['browser']=self.browser_state()
                if action in ('state','profile','layouts'):
                    result['time']=localtime_config.report()
                    result['profile']=device.snapshot(self.win)
                    result['profile']['runtime']['android_bridge']=bool(self.android.runtime)
                    if action=='profile':
                        available={f.get_name() for f in self.win.get_pango_context().list_families()}
                        result['profile']['fonts']=[n for n in ('Inter Variable','MiSans VF') if n in available]
                if action=='layouts':
                    result['layouts']={key:item['title'] for key,item in dianmo.LAYOUTS.items()}
                if action in ('state','panel','layouts'):
                    link,charge=status.devices()
                    result.update(link=link,connectivity=status.network.check_state(),battery=charge or None,center=self.status.pop.get_visible(),resources=status.resources())
                self.send('result',{'id':seq,'data':result})
            except Exception as error:self.send('result',{'id':seq,'error':str(error)})
            return
        if op=='appReceipt':
            if d['ticket'].startswith('brief-'):
                sent=self.briefs.finish(d['ticket'],d.get('status'))
                self.send('result',dict(id=seq,data=sent))
                return
            elif d['ticket'] in self.jobs:
                reply=str(d['status']).replace('\n',' ')
                self.jobs[d['ticket']]=reply if len(reply.encode())<=8000 else 'error: response too large'
            self.send('result',{'id':seq})
            return
        if op=='appManage' and d.get('action')=='remove':
            key=d.get('key')
            if any(p[0]==key for p in self.views if isinstance(p,tuple)) or any(p[0]==key for p in self.stage.named):
                self.send('result',dict(id=seq,error='请先关闭该应用的所有实例'))
                return
            self.close_view(key)
        if op in ('keyboard','keyboardFocus'):
            if op=='keyboard':self.keyboard.show()
            else:
                self.keyboard.draft_view=self.ui if d.get('voiceDraft') is True else None
                self.keyboard.clear()
            self.send('result',{'id':seq})
            return
        if op in ("power","logout"):
            self.exit_code=42 if op=="power" else 0
            Gtk.main_quit()
            return
        if op == "web":
            try:
                self.browse(d['url'])
                self.send('result',{'id':seq})
            except ValueError as e:
                self.send('result',{'id':seq,'error':str(e)})
            return
        if op in ('publicAddress','offerPage','usePage','forgetPage'):
            from web_source import Page
            def failure(error):self.send('result',dict(id=seq,error=error))
            try:
                if op=='usePage':
                    page,self.pending_source=self.pending_source,None
                    if not page:raise ValueError('确认已失效，请重新选择网页')
                    page.use(self,d,session,POOL,finish,failure)
                    return
                if op=='forgetPage':
                    if self.pending_source and d.get('token')==self.pending_source.token:self.pending_source=None
                    value=True
                elif op=='publicAddress':
                    try:value=Page(self).url
                    except ValueError:value=''
                else:
                    self.pending_source=Page(self,visible=d.get('visible',True))
                    value=self.pending_source.offer()
                self.send('result',dict(id=seq,data=value))
            except ValueError as error:failure(str(error))
            except Exception:failure('请在普通浏览器打开公开网页')
            return
        if op=='hideWeb':
            if self.browser and self.sheet.get_visible(): self.hide_browser()
            self.send('result',{'id':seq})
            return
        POOL.submit(session.dispatch,op,d).add_done_callback(finish)

    def instance_request(self,req):
        ticket=req['ticket']
        def result(error,info):
            reply='error '+error if error else json.dumps(info,ensure_ascii=False,separators=(',',':'))
            self.jobs[ticket]=reply.replace('\n',' ') if len(reply.encode())<8000 else 'error 响应过长'
        self.instances.invoke(req,result)
        return False

    def adapt_request(self,req):
        if req.get('action') not in ('list','status','resume'):
            self.android.hide()
            if self.stack.get_visible_child_name()=='native':self.stage.back()
            if self.browser and self.sheet.get_visible():self.hide_browser()
        self.send('action',req)
        return False

    def control(self):
        SOCKET.unlink(missing_ok=True)
        with socket.socket(socket.AF_UNIX) as server:
            server.bind(str(SOCKET))
            os.chmod(SOCKET,0o600)
            server.listen()
            while True:
                peer,_ = server.accept()
                with peer:
                    peer.settimeout(2)
                    try:
                        req = json.loads(peer.makefile('rb').readline(16384))
                        if req['op']=='appTicket':
                            key=req['ticket']
                            if not isinstance(key,str):raise ValueError('无效回执')
                            answer=self.briefs.take(key) if key.startswith('brief-') else self.jobs.get(key,'unknown')
                            peer.sendall((answer+'\n').encode())
                            continue
                        if req['op']=='instance':
                            req=instances.command(req.get('action'),req.get('key'),req.get('name'))
                        elif req['op']=='android':
                            req=android_control.command(req.get('action'),req.get('key',''),req.get('text',''))
                        elif req['op']=='adapt':
                            import adapt
                            req=dict(op='adapt',**adapt.validate(req))
                        elif req['op']=='control':
                            req=controls.validate(req.get('name'),req.get('value',''))
                        elif req['op']=='app':
                            if req.get('action') not in ('show','open','install','update','remove'):raise ValueError('不支持此操作')
                            if req['action']!='show':apps.item(req.get('key'))
                            if req.get('path'):req['path']=str(ws.inside(req['path']))
                        if req['op']=='control' and req['name'] in ('search-brief','search-tool'):
                            key=self.briefs.begin()
                            req['ticket']=key
                            peer.sendall(('ticket '+key+'\n').encode())
                            GLib.idle_add(self.send,'action',req)
                            continue
                        if req['op'] in ('app','control','instance','adapt','android'):
                            if len(self.jobs)>=96:
                                expired=next((k for k,v in self.jobs.items() if v!='pending'),None)
                                if expired is None:raise ValueError('待处理请求过多')
                                self.jobs.pop(expired)
                            ticket=secrets.token_hex(8)
                            req['ticket']=ticket;self.jobs[ticket]='pending'
                            if req['op']=='instance':GLib.idle_add(self.instance_request,req)
                            elif req['op'] in ('adapt','android') or (req['op']=='control' and (req['name'] in ('timezone','session') or req.get('value')=='clock')):GLib.idle_add(self.adapt_request,req)
                            else:GLib.idle_add(self.send,'action',req)
                            peer.sendall(('ticket '+ticket+'\n').encode())
                            continue
                        if req['op'] not in ('open','web','files','volume','pause','resume','settings','install'):
                            raise ValueError("Unknown action")
                        if req.get('path'):
                            req['path']=str(ws.inside(req['path']).relative_to(ws.ROOT))
                        if req['op']=='web' and not web_url(req['url']):
                            raise ValueError('Use an http or https address')
                        GLib.idle_add(self.send,'action',req)
                        peer.sendall(b'queued\n')
                    except Exception as exc:
                        try: peer.sendall(str(exc).encode())
                        except OSError: pass

def first_boot_model():
    hint = Path("/run/agentos/model")
    cfg = Path.home()/".freehand/config.json"
    if cfg.exists():return
    if (Path('/run/agentos/host-chat').exists() or Path('/run/agentos/chat-shared').exists()):
        import chat_link
        if not chat_link.enabled():return
        base,model=chat_link.ORIGIN,"qwen"
    elif not hint.exists():
        return
    else:
        port, model = hint.read_bytes().rstrip(b"\0").decode().split(" ", 1)
        if not 1 <= int(port) <= 65535:
            raise ValueError("Invalid model port")
        base=f"http://10.0.2.2:{int(port)}/v1"
    cfg.parent.mkdir(mode=0o700,exist_ok=True)
    with cfg.open("x") as f:
        json.dump(dict(provider="openai-chat", api_base=base,
                       auth="none", model=model), f)

def main():
    try:
        first_boot_model()
    except (OSError, ValueError) as e:
        print('AgentOS | local model not configured:',e)
    global session
    session=services.Session()
    session.start()
    with subprocess.Popen(["tokencode","web","--port","0","--json","--no-open"],
                          stdout=subprocess.PIPE,text=True) as server:
        try:
            url = json.loads(server.stdout.readline())["url"]
            app = Desktop(url)
            Gtk.main()
            return app.exit_code
        finally:
            if "app" in locals():
                app.android.close()
                app.stage.close()
            server.terminate()
            session.close()

if __name__ == "__main__":
    sys.exit(main())
