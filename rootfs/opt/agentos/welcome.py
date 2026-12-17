import json, sys, time, platform
from pathlib import Path
import gi
import battery
gi.require_version("Gtk","3.0")
gi.require_version("Pango","1.0")
from gi.repository import Pango, Gtk,Gdk,GdkPixbuf,GLib

HERE=Path(__file__).resolve().parent
def box(gap=10,vertical=True):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,spacing=gap)
def style(widget,kind):
    widget.get_style_context().add_class(kind)
    return widget
def label(text,kind='muted'):
    w=style(Gtk.Label(label=text),kind)
    w.set_line_wrap(True)
    w.set_max_width_chars(40)
    return w
def button(text,fn,kind='action'):
    w=style(Gtk.Button(label=text),kind)
    w.connect('clicked',lambda *_:fn())
    return w
def clear(widget):
    for x in widget.get_children():widget.remove(x)

class Window:
    def __init__(self,detail,exitfn):
        css=Gtk.CssProvider()
        css.load_from_data(('''
*{font-family:"Inter Variable","MiSans VF","Noto Sans","Noto Sans CJK SC",sans-serif;font-size:15px;color:#20283b}
window{background-color:#7e9ee1;background-image:url("'''+(HERE/'horizon.svg').as_uri()+'''");background-size:cover;background-position:center}
.card{background:rgba(250,252,255,.955);border:1px solid rgba(255,255,255,.88);border-radius:29px;box-shadow:0 19px 48px rgba(22,38,95,.21);padding:30px 38px}
.phone .card{padding:21px 18px;border-radius:22px}
.phone .head{font-size:22px}
.phone .muted{font-size:13px}
.head{font-weight:700;font-size:25px}
.muted{color:#68728a;font-size:14px}
.white{color:white;font-weight:600;font-size:16px}
.alert{color:#bc3441;font-size:13px}
entry,combobox button{background:white;border-radius:11px;border:1px solid #d7dfee;min-height:39px;padding:1px 13px;box-shadow:none}
entry:focus{border:1px solid #527afa;box-shadow:0 0 0 3px rgba(77,116,255,.13)}
button{background:#edf1fb;border:none;box-shadow:none;border-radius:12px;min-height:38px;padding:3px 14px}
button:hover{background:#dce6ff}
button label{font-weight:500;color:#3356b9}
button.action{background:#315bed}
button.action:hover{background:#244be0}
button.action label,button.glass label{color:white}
button:disabled{opacity:.55}
button.glass{background:rgba(24,47,112,.22);min-height:27px;border-radius:18px}
button.link{background:transparent;min-height:22px;padding:0}
button.link:hover label{color:#183ba2}
progressbar progress{background:#315bed}
''').encode())
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(),css,800)
        self.win=Gtk.Window(title='AgentOS')
        self.win.set_decorated(False)
        monitor=Gdk.Display.get_default().get_monitor(0).get_geometry()
        self.win.set_default_size(monitor.width,monitor.height)
        self.win.move(0,0)
        lay=box(0);self.lay=lay;self.win.add(lay)
        top=box(18,False);self.top=top;top.set_border_width(21)
        top.pack_start(Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(str(HERE/'horizontal-dark.svg'),122,26)),False,False,6)
        self.detail=label(detail,'white')
        top.pack_start(self.detail,False,False,0)
        top.pack_end(button('关机',exitfn,'glass'),False,False,4)
        clock=label(time.strftime('%H:%M'),'white')
        top.pack_end(clock,False,False,0)
        self.meter=box(4,False)
        self.meter.set_no_show_all(True)
        icon=Gtk.Image()
        percent=label('','white')
        percent.set_line_wrap(False)
        digits=Pango.AttrList()
        digits.insert(Pango.attr_font_features_new("tnum=1,kern=0"))
        clock.set_attributes(digits)
        percent.set_attributes(digits)
        self.meter.add(icon)
        self.meter.add(percent)
        icon.show()
        percent.show()
        top.pack_end(self.meter,False,False,0)
        def refresh():
            reading=battery.read()
            if reading:
                icon.set_from_pixbuf(battery.glyph(reading,True))
                percent.set_text(reading.label)
                self.meter.set_tooltip_text(reading.description)
                percent.get_accessible().set_name(reading.description)
            self.meter.set_visible(bool(reading))
            clock.set_text(time.strftime('%H:%M'))
            clock.set_no_show_all(bool(reading and self.width<410))
            clock.set_visible(not clock.get_no_show_all())
            return True
        self.width=monitor.width
        self.refresh_power=refresh
        refresh()
        timer=GLib.timeout_add_seconds(5,refresh)
        self.win.connect('destroy',lambda *_:GLib.source_remove(timer))
        lay.pack_start(top,False,False,0)
        self.card=style(box(12),'card')
        self.narrow=None
        self.card.set_halign(Gtk.Align.CENTER);self.card.set_valign(Gtk.Align.CENTER)
        self.scroll=Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.EXTERNAL,Gtk.PolicyType.AUTOMATIC)
        self.scroll.add(self.card)
        lay.pack_start(self.scroll,True,True,0)
        self.footer=label('AgentOS   0.16 H4.43p2     ·     '+platform.machine(),'white')
        lay.pack_start(self.footer,False,False,22)
        self.win.fullscreen()
        self.win.connect('size-allocate',self.reflow)
        self.reflow(self.win,monitor)

    def reflow(self,window,rect):
        if (self.width<410)!=(rect.width<410):
            self.width=rect.width
            self.refresh_power()
        narrow=rect.width<520
        if self.narrow==narrow:return
        self.narrow=narrow
        ctx=window.get_style_context()
        (ctx.add_class if narrow else ctx.remove_class)('phone')
        self.detail.set_no_show_all(narrow)
        self.detail.set_visible(not narrow)
        self.top.set_spacing(8 if narrow else 18)
        self.top.set_border_width(10 if narrow else 21)
        self.card.set_halign(Gtk.Align.FILL if narrow else Gtk.Align.CENTER)
        self.card.set_size_request(-1 if narrow else 414,-1)
        self.card.set_margin_start(14 if narrow else 0)
        self.card.set_margin_end(14 if narrow else 0)
        GLib.idle_add(self.card.queue_resize)
    def header(self,title,subtitle):
        clear(self.card)
        self.emblem=Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(str(HERE/'mark.svg'),70,70))
        self.card.add(self.emblem)
        self.card.add(label(title,'head'));self.card.add(label(subtitle))
    def show(self):
        self.win.show_all()
        self.win.present()

class Greeter(Window):
    def __init__(self):
        data=json.loads(sys.stdin.readline())
        self.sharing=data.get('sharing') if isinstance(data,dict) else None
        self.users=data['users'] if self.sharing else data
        super().__init__('本机账户',lambda: self.send('power'))
        import dianmo
        self.keyboard=dianmo.Keyboard(self.win,self.lay,login=True)
        self.keyboard.rows.connect('notify::visible',self.compact)
        self.page(not self.users)
    def compact(self,*_):
        active=self.keyboard.rows.get_visible()
        self.footer.set_visible(not active)
        self.emblem.set_visible(not active)
        self.top.set_border_width(9 if active or self.narrow else 21)
        self.card.set_spacing(7 if active else 12)
        if active:GLib.idle_add(self.reveal_focus)
    def reveal_focus(self):
        field=self.win.get_focus()
        if isinstance(field,Gtk.Entry):
            point=field.translate_coordinates(self.card,0,0)
            if point:self.scroll.get_vadjustment().clamp_page(point[1],point[1]+field.get_allocated_height()+64)
        return False
    @staticmethod
    def secret(hint):
        field=Gtk.Entry(placeholder_text=hint,visibility=False)
        field.set_input_purpose(Gtk.InputPurpose.PASSWORD)
        side=Gtk.EntryIconPosition.SECONDARY
        field.set_icon_from_icon_name(side,'view-reveal-symbolic')
        field.set_icon_tooltip_text(side,'按住查看密码')
        field.connect('icon-press',lambda e,i,event:e.set_visibility(True))
        field.connect('icon-release',lambda e,i,event:e.set_visibility(False))
        field.connect('focus-out-event',lambda e,event:e.set_visibility(False))
        return field
    def manage(self,name):
        allowed=name in self.sharing['allowed']
        action='停止共享' if allowed else '允许使用'
        self.header('个人电脑加速',('取消 '+name+' 的本机推理权限，保留对话和文件。' if allowed else
            '授权 '+name+' 使用电脑上的模型。对话由电脑处理，其他账户看不到。'))
        self.password.set_text('')
        self.card.add(label('请机主 '+self.sharing['owner']+' 输入密码确认'))
        self.ownerkey=self.secret('机主 '+self.sharing['owner']+' 的密码')
        self.keyboard.watch(self.ownerkey)
        self.card.add(self.ownerkey)
        self.error=label('','alert')
        self.card.add(self.error)
        def apply():
            self.send('access',name=name,allow=not allowed,ownerKey=self.ownerkey.get_text())
            self.ownerkey.set_text('')
            result=json.loads(sys.stdin.readline())
            if not result.get('ok'):
                self.error.set_text(result.get('error','暂时无法修改'))
                self.ownerkey.grab_focus()
                return
            self.sharing=result['sharing']
            self.page(False,name)
        self.ownerkey.connect('activate',lambda *_:apply())
        self.card.add(button(action,apply))
        self.card.add(button('返回登录',lambda:self.page(False,name),'link'))
        self.show()
        self.compact()
        self.ownerkey.grab_focus()
    def page(self,create,selected=None):
        self.create=create
        self.header('欢迎使用 AgentOS' if not self.users else '创建新用户' if create else '欢迎回来',
                    '请取一个用户名，以小写英文字母开头' if create else '登录以继续上次的工作')
        if create:
            self.name=Gtk.Entry(placeholder_text='用户名  ·  小写英文字母开头')
        else:
            self.name=Gtk.ComboBoxText()
            for u in self.users:self.name.append_text(u)
            self.name.set_active(self.users.index(selected) if selected in self.users else 0)
        self.card.add(self.name)
        self.password=self.secret('密码  ·  8 到 128 个字符' if create else '输入密码')
        self.card.add(self.password)
        if create:
            self.repeat=self.secret('再次输入密码')
            self.card.add(self.repeat)
            self.name.connect('activate',lambda *_:self.password.grab_focus())
            self.password.connect('activate',lambda *_:self.repeat.grab_focus())
        self.authorize=None
        if self.sharing and self.sharing['owner'] and create:
            self.authorize=Gtk.CheckButton(label='使用电脑上的模型')
            self.card.add(self.authorize)
            notice=label('请机主 '+self.sharing['owner']+' 输入密码授权')
            notice.set_no_show_all(True)
            self.card.add(notice)
            self.ownerkey=self.secret('机主 '+self.sharing['owner']+' 的密码')
            self.keyboard.watch(self.ownerkey)
            self.ownerkey.set_no_show_all(True)
            self.card.add(self.ownerkey)
            def toggle(check):
                self.ownerkey.set_text('')
                notice.set_visible(check.get_active())
                self.ownerkey.set_visible(check.get_active())
                if check.get_active():self.ownerkey.grab_focus()
            self.authorize.connect('toggled',toggle)
            self.ownerkey.connect('activate',lambda *_:self.submit())
        (self.repeat if create else self.password).connect('activate',lambda *_:self.ownerkey.grab_focus() if self.authorize and self.authorize.get_active() else self.submit())
        self.error=label('','alert')
        self.card.add(self.error)
        self.go=button('创建并进入' if create else '登录',self.submit)
        self.card.add(self.go)
        if self.users:self.card.add(button('返回登录' if create else '创建新用户',lambda:self.page(not create),'link'))
        if self.sharing and not create and len(self.users)>1:
            control=button('',lambda:self.manage(self.name.get_active_text()),'link')
            def refresh(combo):
                account=combo.get_active_text()
                control.set_visible(account!=self.sharing['owner'])
                control.set_label('已授权电脑加速  ·  管理' if account in self.sharing['allowed'] else '授权使用电脑加速')
                self.password.set_text('')
            self.card.add(control)
            control.set_no_show_all(True)
            control.get_child().show()
            self.name.connect('changed',refresh)
            refresh(self.name)
        self.card.add(label('电脑处理获授权账户的对话  ·  数据各自保留' if self.sharing else '可离线使用  ·  共享模型，文件与会话各自保留'))
        for entry in ([self.name,self.password,self.repeat] if create else [self.password]):
            self.keyboard.watch(entry)
        self.show()
        self.compact()
        (self.name if create else self.password).grab_focus()
        print('AgentOS | welcome ready',file=sys.stderr,flush=True)
    def send(self,op,**data):
        print(json.dumps(dict(action=op,**data)),flush=True)
    def submit(self):
        pw=self.password.get_text()
        if self.create and not 8<=len(pw)<=128:
            self.error.set_text('密码需要 8 到 128 个字符')
            self.password.grab_focus()
            return
        if self.create and pw!=self.repeat.get_text():
            self.repeat.grab_focus()
            self.error.set_text('两次输入的密码不一致')
            return
        name=self.name.get_text().strip() if self.create else self.name.get_active_text()
        extra={}
        if self.authorize and self.authorize.get_active():
            extra=dict(allow=True,ownerKey=self.ownerkey.get_text())
            self.ownerkey.set_text('')
        self.send('create' if self.create else 'login',name=name,password=pw,**extra)
        reply=json.loads(sys.stdin.readline())
        if reply.get('ok'):Gtk.main_quit()
        else:self.error.set_text(reply.get('error','登录失败'))
if __name__=='__main__':
    app=Greeter()
    Gtk.main()
