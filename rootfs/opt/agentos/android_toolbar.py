"""Android application toolbar."""
from gi.repository import Gtk,Gdk,Pango,GLib
from navigation import Navigation,AdaptiveBar,picture,style

class Toolbar(Navigation):
    def __init__(self,view,title):
        self.view=view
        self.images=[]
        self.bar=bar=style(AdaptiveBar(),'androidbar')
        self.menu=menu=style(Gtk.MenuButton(),'options')
        self.back=self.button('安卓应用内返回','back',lambda:view.send('back'),'返回')
        self.back.set_tooltip_text('在应用内返回  Alt + ←')
        self.chat=self.button('回到对话','chat',view.chat,'回到对话')
        style(self.chat,'chat')
        menu.add(self.icon('more'))
        menu.set_tooltip_text('更多应用操作')
        # A stationary pointer can surface a tooltip over the first menu item.
        menu.connect('toggled',lambda b:b.set_has_tooltip(not b.get_active()))
        menu.get_accessible().set_name('更多应用操作')
        menu.set_focus_on_click(False)
        self.pop=style(Gtk.Popover.new(menu),'androidoptions')
        self.pop.set_position(Gtk.PositionType.BOTTOM)
        menu.set_popover(self.pop)
        options=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=2)
        self.reconnect=self.item('重新连接画面','不重新启动应用','reconnect',view.reconnect)
        self.reopen=self.item('重新打开应用','可能回到应用首页','open',view.open)
        options.add(self.reconnect)
        options.add(self.reopen)
        self.pop.add(options)
        options.show_all()

        left=Gtk.Box()
        left.add(self.back)
        right=Gtk.Box(spacing=4)
        right.add(self.chat)
        right.add(menu)
        bar.pack_start(left,False,False,0)
        bar.pack_end(right,False,False,0)
        center=Gtk.Box(spacing=7)
        center.set_valign(Gtk.Align.CENTER)
        name=title.removesuffix(' · 分身') or 'Android 应用'
        mark='book' if name=='轻阅' else 'note' if name.startswith('随手记') else 'app'
        self.mark=self.icon(mark)
        center.add(self.mark)
        self.name=name
        self.title=style(Gtk.Label(label=name),'appname')
        self.title.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self.title.set_tooltip_text(title or name)
        self.title.get_accessible().set_name(title or name)
        center.add(self.title)
        if view.app.user or title.endswith(' · 分身'):
            center.add(style(Gtk.Label(label='分身'),'clone'))
        bar.set_center_widget(center)
        self.compact=self.pending=None
        bar.connect('destroy',self.dispose)
        bar.connect('size-allocate',self.resize)
        self.back.caption.set_no_show_all(True)
        self.chat.caption.set_no_show_all(True)
        self.mark.set_no_show_all(True)
        self.theme(view.desk.status.dark)
        self.enabled(False)

    def theme(self,dark):
        for item in (self.bar,self.pop,self.view.box):
            ctx=item.get_style_context()
            (ctx.add_class if dark else ctx.remove_class)('night')
        for image,name in self.images:image.set_from_pixbuf(picture(name,dark))

    def dispose(self,*_):
        if self.pending:GLib.source_remove(self.pending)
        self.pending=None
        self.pop.destroy()

    def resize(self,bar,rect):
        if self.pending is None:self.pending=GLib.idle_add(self.labels)

    def labels(self):
        self.pending=None
        bar=self.bar
        width=bar.get_allocated_width()
        state=(width<540,width<360)
        if self.compact==state:return
        self.compact=state
        self.title.set_text(self.name.replace(" · "," ") if state[1] else self.name)
        self.back.caption.set_visible(not state[0])
        self.chat.caption.set_visible(not state[0])
        self.mark.set_visible(not state[1])
        ctx=bar.get_style_context()
        (ctx.add_class if state[0] else ctx.remove_class)('compact')

    def item(self,label,detail,icon,fn):
        def run():
            self.pop.popdown()
            if self.view.ready and self.view.box.get_mapped():fn()
        return self.button(label,icon,run,detail=detail)

    def enabled(self,ready):
        self.back.set_sensitive(ready)
        self.menu.set_sensitive(ready)
        if not ready and self.pop.get_visible():self.pop.popdown()

    def key(self,win,event):
        if not self.bar.get_mapped() or self.pop.get_visible():return False
        state=event.state&Gtk.accelerator_get_default_mod_mask()
        if self.view.cancel_prepare and ((not state and event.keyval==Gdk.KEY_Escape)
                or (state==Gdk.ModifierType.MOD1_MASK and event.keyval==Gdk.KEY_Left)):
            self.view.chat()
            return True
        if state==Gdk.ModifierType.MOD1_MASK and event.keyval==Gdk.KEY_Left:
            if self.back.get_sensitive():self.view.send('back')
            return True
        return False
