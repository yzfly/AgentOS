"""Trusted controls above an unprivileged WebKit view. Never inject code into a page."""
from gi.repository import Gtk,Gdk,GLib,Pango,WebKit2 as Web
from navigation import Navigation,AdaptiveBar,picture,style

class Toolbar(Navigation):
    actions={'back':'后退','forward':'前进','reload':'刷新','stop':'停止加载','close':'关闭网页'}

    def __init__(self,desk,sheet,view,key,home,allowed):
        self.desk,self.sheet,self.view=desk,sheet,view
        self.identity,self.allowed=key,allowed
        self.images=[]
        self.committed=None
        self.pending=self.resize_id=self.failed=None
        self.started=self.stop_pending=False
        self.dark=desk.status.dark
        self.bar=bar=style(AdaptiveBar(spacing=3),'webbar')
        self.back=self.button('返回上一页','back',lambda:self.run('back'),'返回')
        self.forward=self.button('前进一页','forward',lambda:self.run('forward'))
        self.refresh=self.button('刷新网页','reload',self.refresh_page)
        self.back.set_tooltip_text('返回上一页  Alt + ←')
        self.forward.set_tooltip_text('前进一页  Alt + →')
        self.chat=style(self.button('回到对话','chat',self.chat_now,'回到对话'),'chat')
        self.menu=Gtk.MenuButton()
        self.menu.add(self.icon('more'))
        self.menu.set_tooltip_text('更多网页操作')
        self.menu.get_accessible().set_name('更多网页操作')
        self.menu.set_focus_on_click(False)
        self.pop=style(Gtk.Popover.new(self.menu),'weboptions')
        self.pop.set_position(Gtk.PositionType.BOTTOM)
        self.menu.set_popover(self.pop)
        choices=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=2)
        self.pop.add(choices)
        def option(name,detail,icon,fn):
            def activate():
                self.pop.popdown()
                if self.active():fn()
            b=self.button(name,icon,activate,detail=detail)
            choices.add(b)
            return b
        if home:option('应用首页','回到此网页应用的起始页','home',lambda:view.load_uri(home))
        self.next_item=option('前进','前往下一条浏览记录','forward',lambda:self.run('forward'))
        self.share=option('将网址加入对话','只放入输入框，由你发送','link',self.compose_link)
        if not key:
            self.compare=option('加入网页比较','由你选择任务和读取范围','book',lambda:desk.send('comparePage',None))
        self.close=style(option('关闭网页','结束浏览，未保存的内容可能丢失','close',lambda:self.confirm('close')),'danger')
        choices.show_all()
        self.confirmation=style(Gtk.Popover.new(self.menu),'weboptions')
        self.confirmation.set_position(Gtk.PositionType.BOTTOM)
        self.confirmation.connect('closed',lambda *_:self.cancel())
        confirm=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=6)
        confirm.set_border_width(6)
        self.question=style(Gtk.Label(xalign=0),'question')
        self.detail=style(Gtk.Label(xalign=0),'detail')
        confirm.add(self.question)
        confirm.add(self.detail)
        buttons=Gtk.Box(spacing=6,homogeneous=True)
        self.cancel_button=Gtk.Button(label='取消')
        self.cancel_button.connect('clicked',lambda *_:self.cancel())
        self.accept=style(Gtk.Button(),'accept')
        self.accept.connect('clicked',lambda *_:self.answer())
        buttons.add(self.cancel_button)
        buttons.add(self.accept)
        confirm.add(buttons)
        self.confirmation.add(confirm)
        confirm.show_all()

        self.entry=entry=Gtk.Entry()
        entry.set_valign(Gtk.Align.CENTER)
        entry.set_width_chars(1)
        entry.set_input_purpose(Gtk.InputPurpose.URL)
        entry.set_placeholder_text('输入网址')
        entry.get_accessible().set_name('网页地址')
        entry.set_tooltip_text('网页地址  Ctrl + L')
        entry.set_direction(Gtk.TextDirection.LTR)
        desk.keyboard.watch(entry)
        entry.connect('activate',self.navigate)
        entry.connect('key-press-event',self.entry_key)
        bar.add(self.back)
        bar.add(self.forward)
        if isinstance(key,tuple):
            tag=style(Gtk.Label(label=key[1]),'instance')
            tag.set_valign(Gtk.Align.CENTER)
            tag.set_max_width_chars(5)
            tag.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            tag.set_tooltip_text(key[1])
            bar.add(tag)
        bar.pack_start(entry,True,True,1)
        for b in (self.refresh,self.chat,self.menu):bar.add(b)
        self.forward.show_all()
        for w in (self.back.caption,self.chat.caption,self.forward):w.set_no_show_all(True)
        self.pages=Gtk.Stack()
        self.pages.set_homogeneous(False)
        self.pages.add_named(view,'page')
        self.warning=style(Gtk.Box(orientation=Gtk.Orientation.VERTICAL),'webnotice')
        card=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=10)
        card.set_valign(Gtk.Align.CENTER)
        card.set_halign(Gtk.Align.CENTER)
        self.warning.pack_start(card,True,True,0)
        self.art=Gtk.Image()
        self.heading=style(Gtk.Label(),'heading')
        self.reason=Gtk.Label()
        buttons=Gtk.Box(spacing=10)
        buttons.set_halign(Gtk.Align.CENTER)
        buttons.set_margin_top(12)
        self.previous=Gtk.Button(label='回到原页')
        self.previous.connect('clicked',lambda *_:self.return_page())
        self.retry=style(Gtk.Button(label='重试'),'primary')
        self.retry.connect('clicked',lambda *_:self.retry_page())
        for b in (self.previous,self.retry):
            b.set_no_show_all(True)
            buttons.add(b)
        for w in (self.art,self.heading,self.reason,buttons):card.add(w)
        self.pages.add_named(self.warning,'error')
        sheet.pack_start(bar,False,False,0)
        sheet.pack_start(self.pages,True,True,0)
        bar.connect('size-allocate',self.resize)
        bar.connect('unmap',lambda *_:self.cancel())
        bar.connect('destroy',self.dispose)
        self.hook=desk.win.connect('key-press-event',self.key)
        view.connect('notify::uri',self.uri)
        view.connect('notify::is-loading',self.update)
        view.connect('load-changed',self.changed)
        view.connect('load-failed',self.fail)
        self.history=view.get_back_forward_list()
        self.history_hook=self.history.connect('changed',self.history_changed)
        self.theme(self.dark)

    def active(self):
        return self.desk.browser is self.view and self.bar.get_mapped()

    def dispose(self,*_):
        self.cancel()
        if self.resize_id:GLib.source_remove(self.resize_id)
        if self.desk.win.handler_is_connected(self.hook):self.desk.win.disconnect(self.hook)
        if self.history.handler_is_connected(self.history_hook):self.history.disconnect(self.history_hook)
        self.pop.destroy()
        self.confirmation.destroy()

    def theme(self,dark):
        self.dark=dark
        self.art.set_from_pixbuf(picture('cloud',dark))
        for w in (self.bar,self.pop,self.confirmation,self.warning):
            ctx=w.get_style_context()
            (ctx.add_class if dark else ctx.remove_class)('night')
        for img,name in self.images:img.set_from_pixbuf(picture(name,dark))
        self.update()

    def resize(self,*_):
        if not self.resize_id:self.resize_id=GLib.idle_add(self.fit)

    def fit(self):
        self.resize_id=None
        width=self.bar.get_allocated_width()
        wide=width>=560
        self.back.caption.set_visible(wide)
        self.chat.caption.set_visible(wide)
        self.forward.set_visible(width>=480)
        ctx=self.bar.get_style_context()
        (ctx.remove_class if wide else ctx.add_class)('compact')
        return False

    def clear_error(self):
        self.failed=None
        self.pages.set_visible_child_name('page')
        self.update()

    def error_page(self):
        return self.pages.get_visible_child_name()=='error'

    def return_page(self):
        self.clear_error()
        self.restore_address()
        self.view.grab_focus()

    def notify(self,text,uri=None):
        self.failed=uri
        self.heading.set_text('网页未能加载' if uri else '请检查网址')
        self.reason.set_text(text)
        self.retry.set_visible(bool(uri))
        self.previous.set_visible(bool(self.history.get_current_item()))
        self.pages.set_visible_child_name('error')
        self.update()
        if self.active() and uri:self.retry.grab_focus()

    def navigate(self,entry):
        addr=entry.get_text().strip()
        if '://' not in addr:addr='https://'+addr
        if not self.allowed(addr):
            self.notify('请输入有效的 HTTP 或 HTTPS 网址')
            return
        self.view.load_uri(addr)
        self.view.grab_focus()

    def retry_page(self):
        if self.failed and self.allowed(self.failed):
            addr=self.failed
            self.view.load_uri(addr)
            self.view.grab_focus()

    def uri(self,*_):
        self.cancel()
        if not self.error_page():self.restore_address()
        self.update()

    def restore_address(self):
        self.entry.set_text(self.view.get_uri() or '')
        self.entry.set_position(0)

    def entry_key(self,entry,event):
        if event.keyval!=Gdk.KEY_Escape:return False
        self.return_page()
        return True

    def history_changed(self,*_):
        self.cancel()
        self.update()

    def changed(self,view,event):
        if event==Web.LoadEvent.STARTED:
            self.committed=None
            self.started=True
            self.cancel()
            if self.stop_pending:
                self.stop_pending=False
                view.stop_loading()
        elif event==Web.LoadEvent.COMMITTED:
            import comparison
            self.committed=(object(),comparison.now())
            self.clear_error()
            self.restore_address()
        elif event==Web.LoadEvent.FINISHED:
            self.started=self.stop_pending=False
        self.update()

    def fail(self,view,event,uri,error):
        if error.matches(Web.network_error_quark(),Web.NetworkError.CANCELLED):return False
        self.cancel()
        self.entry.set_text(uri)
        self.entry.set_position(0)
        self.notify('检查网络连接或代理设置后再试。',uri)
        return True

    def update(self,*_):
        v=self.view
        self.back.set_sensitive(self.previous.get_visible() if self.error_page() else v.can_go_back())
        self.forward.set_sensitive(not self.error_page() and v.can_go_forward())
        self.next_item.set_sensitive(not self.error_page() and v.can_go_forward())
        self.share.set_sensitive(bool(v.get_uri()) and not v.is_loading() and not self.error_page())
        if not self.identity:
            self.compare.set_sensitive(self.share.get_sensitive() and (v.get_uri() or '').startswith('https://') and bool(self.committed))
        loading=v.is_loading()
        label='停止加载' if loading else '刷新网页'
        self.refresh.get_accessible().set_name(label)
        self.refresh.set_tooltip_text(label+('  Esc' if loading else '  Ctrl + R'))
        image=self.refresh.get_child().get_children()[0]
        image.set_from_pixbuf(picture('stop' if loading else 'reload',self.dark))

    def refresh_page(self):
        if self.failed and not self.view.is_loading():self.retry_page()
        else:self.run('stop' if self.view.is_loading() else 'reload')

    def chat_now(self):
        if not self.active():return
        self.desk.hide_browser()
        self.desk.status.dispatch('panel','agent')

    def compose_link(self):
        uri=self.view.get_uri()
        if uri and self.allowed(uri):
            self.chat_now()
            self.desk.send('link',uri)

    def key(self,win,event):
        if not self.active() or self.pending or self.pop.get_visible():return False
        focus=win.get_focus()
        if not focus or not focus.is_ancestor(self.sheet):return False
        state=event.state&Gtk.accelerator_get_default_mod_mask()
        if state==Gdk.ModifierType.CONTROL_MASK:
            if event.keyval in (Gdk.KEY_l,Gdk.KEY_L):
                self.entry.grab_focus()
                self.entry.select_region(0,-1)
                return True
            if event.keyval in (Gdk.KEY_r,Gdk.KEY_R):
                if not self.view.is_loading():self.refresh_page()
                return True
        if state==Gdk.ModifierType.MOD1_MASK and event.keyval in (Gdk.KEY_Left,Gdk.KEY_Right):
            self.run('back' if event.keyval==Gdk.KEY_Left else 'forward')
            return True
        if not state and event.keyval==Gdk.KEY_Escape and self.view.is_loading() and focus is self.view:
            self.run('stop')
            return True
        return False

    def available(self,action):
        v=self.view
        return self.active() and {'back':self.back.get_sensitive(),'forward':self.forward.get_sensitive(),
                'stop':v.is_loading(),'reload':not v.is_loading(),'close':True}.get(action,False)

    def run(self,action):
        if not self.available(action):return False
        v=self.view
        if action=='back' and self.error_page():self.return_page()
        elif action=='stop' and not self.started:
            # WebKit marks loading before the navigation policy has been accepted.
            self.stop_pending=True
        elif action=='reload' and self.failed:self.retry_page()
        else:
            v.grab_focus()
            {'back':v.go_back,'forward':v.go_forward,'stop':v.stop_loading,
             'reload':v.reload,'close':v.try_close}[action]()
        return True

    def confirm(self,action,done=None):
        if self.pending or not self.available(action):
            if done:done('当前页面无法执行此操作',None)
            return
        label=self.actions[action]
        self.pending=(action,done,self.view.get_uri(),self.history.get_current_item())
        target={'back':'返回上一页','forward':'前往下一页','reload':'刷新当前网页','stop':'停止加载','close':'关闭网页'}[action]
        self.question.set_text(('允许助手' if done else '')+target+'？')
        self.detail.set_text('未保存的内容可能丢失。' if action!='stop' else '已加载的部分会保留。')
        self.accept.set_label(label)
        ctx=self.accept.get_style_context()
        (ctx.add_class if action=='close' else ctx.remove_class)('danger')
        self.confirmation.popup()
        self.cancel_button.grab_focus()

    def cancel(self):
        pending,self.pending=self.pending,None
        if not pending:return
        self.confirmation.popdown()
        if pending[1]:pending[1](None,False)

    def answer(self):
        pending,self.pending=self.pending,None
        if not pending:return
        self.confirmation.popdown()
        action,done,uri,item=pending
        if (self.view.get_uri()!=uri or self.history.get_current_item()!=item
                or not self.run(action)):
            if done:done('页面已变化，请重新确认',None)
            return
        if done:done(None,dict(action=action,status='requested'))
