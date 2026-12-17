"""Dianmo for GTK 3. One keyboard per private session, no clipboard or global grabs."""
import gi, os, unicodedata
from pathlib import Path
gi.require_version('Gtk','3.0')
gi.require_version('Gdk','3.0')
from gi.repository import Gtk,Gdk,GLib,Pango
from dianmo_engine import Controller,LAYOUTS,COMPOSING,JAMO

CSS=b'''
.dm {background:#f8f9fc; border-top:1px solid #e7ebf2; padding:3px 12px;}
.dm label {font-family:"Inter Variable","MiSans VF","Noto Sans","Noto Sans CJK SC",sans-serif;font-size:14px;color:#1e2b48;}
.dm .brand {font-size:13px;font-weight:600;color:#465570;padding:0 5px;}
.dm .pre {font-size:16px;color:#284dc3;font-weight:600;}
.dm button {background:#fff;border:1px solid #dce1ee;box-shadow:0 1px 0 #bbc5d5;border-radius:9px;padding:0 4px;min-height:35px;min-width:0;}
.dm button label {font-weight:500;font-size:18px;}
.dm button.tool {background:#ebeff6;border:0;box-shadow:none;padding:0 9px;}
.dm button.tool label {font-size:14px;color:#233864;}
.dm button.word {background:#f5f8ff;box-shadow:none;}
.dm button.word label {font-size:16px;}
.dm button.primary {background:#345df2;border:0;box-shadow:none;}
.dm button.primary label {color:white;}
.dm button:hover {background:#c4d3ff;}
.dm button.primary:hover {background:#274ddd;}
.dm button:active {background:#2346bd;}
.dm button:active label {color:white;}
.dm .compact button {padding:0;min-height:32px;}
.dm .compact button label {font-size:15px;}
'''
CSS+=b'''
.dm label.hint {font-size:12px;color:#616c81;}
.dm button.tool {min-height:30px;}
.dm button.tool label {font-size:13px;}
.dm button.expand {min-height:30px;padding:0 14px;background:#e6eeff;}
.dm button.expand label {font-size:13px;color:#215dd3;}
.dm button.expand:hover {background:#cfdeff;}
'''
ROWS=[list(range(10,22)),list(range(24,36)),[38,39,40,41,42,43,44,45,46,47,48,51],list(range(52,62))]
def style(widget,name):
    widget.get_style_context().add_class(name)
    return widget
def box(vertical=False,spacing=5):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,spacing=spacing)
def remove_all(parent):
    for w in parent.get_children():parent.remove(w)
def label(text,kind):
    w=style(Gtk.Label(label=text),kind)
    w.set_ellipsize(Pango.EllipsizeMode.END)
    return w
def button(text,fn,kind='tool'):
    b=style(Gtk.Button(label=text),kind)
    b.set_can_focus(False)
    b.set_focus_on_click(False)
    b.get_child().set_ellipsize(Pango.EllipsizeMode.END)
    b.connect('clicked',lambda _:fn())
    return b

def fit_key_text(widget,alloc):
    # Some Indic and dead-key glyphs are wider than a physical key. Measure
    # an unbounded layout so that the ellipsis never becomes the next sample.
    if getattr(widget,'key_width',None)==alloc.width or alloc.width<2:return
    widget.key_width=alloc.width
    layout=widget.create_pango_layout(widget.get_text())
    width=layout.get_pixel_size()[0]
    attrs=None
    if width>alloc.width:
        # Font fallback and hinting can round a mark up by a pixel.
        scale=(alloc.width-3)/width
        for _ in range(5):
            attrs=Pango.AttrList()
            attrs.insert(Pango.attr_scale_new(scale))
            layout.set_attributes(attrs)
            if layout.get_pixel_size()[0]<=alloc.width-1:break
            scale*=.90
    if attrs or widget.get_attributes():widget.set_attributes(attrs)

class Keyboard:
    def __init__(self,win,parent,login=False,runner=None):
        self.win=win
        self.login=login
        self.ctrl=Controller(runner)
        self.pref=Path.home()/'.config/agentos/input'
        self.last='zh'
        self.draft_view=None
        self.draft_status=None
        self.draft_pending=False
        if not login:
            try:
                current,last=self.pref.read_text().strip().split()
                if current in LAYOUTS:self.ctrl.language(current)
                if last in LAYOUTS and last!='us':self.last=last
            except (ValueError,OSError):pass
        self.shift=self.alt=self.symbols=self.opened=self.menu=False
        self.secure=login
        self.panel=style(box(True),'dm')
        parent.pack_end(self.panel,False,False,0)
        css=Gtk.CssProvider();css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(win.get_screen(),css,850)
        self.bar=box()
        self.panel.add(self.bar)
        self.logo=label('点墨  Dianmo','brand')
        self.bar.add(self.logo)
        self.lang=button('',self.languages)
        self.lang.set_tooltip_text('选择输入语言    Ctrl + Space 切换中英文或上次使用的语言')
        self.bar.add(self.lang)
        self.choices=box()
        self.bar.pack_start(self.choices,True,True,0)
        self.expand=button('键盘',self.toggle,'primary')
        style(self.expand,"expand")
        self.expand.set_tooltip_text('显示或隐藏触屏键盘   F8')
        self.bar.add(self.expand)
        self.rows=box(True)
        self.panel.add(self.rows)
        self.rows.set_no_show_all(True)
        self.width=win.get_allocated_width()
        self.panel.show_all()
        self.redraw()
        win.connect('key-press-event',self.physical)
        win.connect('set-focus',self.focus)
        win.connect('focus-out-event',self.lost)
        win.connect('destroy',lambda *_:self.ctrl.close())
        win.connect('configure-event',self.resize)
    def resize(self,w,event):
        self.fit_width(event.width)
        return False
    def fit_width(self,width):
        # During configure-event the prior allocation can still be visible.
        if width!=self.width:
            self.width=width
            self.redraw()
    def lost(self,*args):
        self.clear()
        return False
    def clear(self):
        self.ctrl.clear();self.candidates()
    def focus(self,win,target):
        self.clear()
        self.security(target)
    def watch(self,w):
        w.add_events(Gdk.EventMask.TOUCH_MASK)
        w.connect('button-press-event',self.pointer)
        w.connect('touch-event',self.touch)
        if hasattr(w,'get_input_method_context'):
            ctx=w.get_input_method_context()
            if ctx:ctx.connect('notify::input-purpose',lambda *_:self.security(w))
            w.connect('load-changed',lambda *_:self.clear())
    def pointer(self,w,e):
        # When a draft has uncommitted candidates, the WebKit focus change
        # handles clearing them. A tap on a disabled action is not a commit.
        if w is not self.draft_view:self.clear()
        return False
    def touch(self,w,e):
        if e.type==Gdk.EventType.TOUCH_BEGIN:
            self.pointer(w,e)
            if isinstance(w,(Gtk.Entry,Gtk.TextView)):GLib.idle_add(self.show)
        return False
    def security(self,w):
        sensitive=self.login or isinstance(w,Gtk.Entry) and not w.get_visibility()
        if hasattr(w,'get_input_method_context'):
            ctx=w.get_input_method_context()
            sensitive=bool(ctx and ctx.get_input_purpose().value_nick in ('password','pin'))
        if self.secure!=sensitive:
            self.ctrl.clear();self.secure=sensitive
            self.shift=self.alt=self.symbols=self.menu=False
            self.redraw()
    def code(self):
        return 'us' if self.secure or self.symbols else self.ctrl.code
    def choose(self,code):
        self.ctrl.language(code)
        if code!='us':self.last=code
        if not self.login:
            try:
                self.pref.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                temp=self.pref.with_suffix('.tmp')
                temp.write_text(code+' '+self.last)
                temp.replace(self.pref)
            except OSError:pass
        self.shift=self.alt=self.symbols=self.menu=False
        self.redraw()
    def languages(self):
        if self.secure:return
        self.menu=not self.menu
        self.redraw()
    def toggle(self):
        self.opened=not self.opened if not self.menu else False
        self.menu=self.shift=self.alt=self.symbols=False
        self.clear();self.redraw()
    def show(self):
        if not self.opened:
            self.opened=True
            self.menu=False
            self.redraw()
        return False
    def flip(self,field):
        if field=='symbols':self.clear();self.alt=self.shift=False
        setattr(self,field,not getattr(self,field))
        self.redraw()
    def page(self,delta):
        self.ctrl.page+=delta
        self.candidates()
    def candidates(self):
        c=self.ctrl
        remove_all(self.choices)
        width=self.width
        self.count=max(1,min(7,(width-460)//88))
        # Reserve the narrow bar for composing. Language selection returns on commit or clear.
        composing=bool(c.preedit or c.accent)
        pending=self.draft_view is not None and composing
        if pending!=self.draft_pending:
            self.draft_pending=pending
            if self.draft_status:self.draft_status(pending)
        self.lang.set_no_show_all(width<420 and composing)
        self.lang.set_visible(not self.lang.get_no_show_all())
        if composing:
            s=label(c.preedit or '◌'+c.accent,'pre')
            s.set_max_width_chars(14 if width>=800 else 7)
            self.choices.add(s)
            if c.page:self.choices.add(button('‹',lambda:self.page(-1)))
            start=c.page*self.count
            for i,text in enumerate(c.words[start:start+self.count]):
                b=button((str(i+1)+' ' if width>700 and c.code!='t9' else '')+text,lambda n=i:self.press('pick '+str(start+n)),'word' if i else 'primary')
                b.get_child().set_max_width_chars(8)
                b.set_tooltip_text(text)
                self.choices.pack_start(b,True,True,0)
            if len(c.words)>start+self.count:self.choices.add(button('›',lambda:self.page(1)))
            self.choices.add(button('×',self.clear))
        elif width>=740:
            hint='仅使用英文键位，不显示候选' if self.secure else 'Ctrl + Space  切换语言     ·     F8  屏幕键盘'
            self.choices.pack_start(label(hint,'hint'),True,True,0)
        self.choices.show_all()
        if width<680 or self.login:self.logo.hide()
        else:self.logo.show()
        if hasattr(self,"on_state"):self.on_state()
    def mapped(self,num,shift=False,alt=False):
        code=self.code()
        levels=LAYOUTS[code]['keys'].get(str(num))
        if not levels:return ''
        return levels[int(shift)+int(alt)*2] or levels[int(shift)] or levels[0]
    def redraw(self):
        small=self.width<700
        code=self.code()
        self.lang.set_label('键位  ·  US' if self.secure else LAYOUTS[self.ctrl.code]['title']+'  ▾')
        self.lang.set_sensitive(not self.secure)
        self.expand.set_label('收起' if self.opened or self.menu else '键盘')
        self.candidates()
        self.rows.hide()
        remove_all(self.rows)
        if not self.opened and not self.menu:return
        if small:style(self.rows,'compact')
        else:self.rows.get_style_context().remove_class('compact')
        if self.menu:
            grid=Gtk.Grid(column_homogeneous=True,column_spacing=6,row_spacing=6)
            cols=3 if small else 6
            for i,(key,item) in enumerate(LAYOUTS.items()):
                b=button(item['title'],lambda k=key:self.choose(k),'primary' if key==self.ctrl.code else 'tool')
                b.set_size_request(-1,42)
                grid.attach(b,i%cols,i//cols,1,1)
            scroll=Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
            scroll.set_min_content_height(min(290,max(160,int(self.win.get_allocated_height()*.37))))
            scroll.add(grid);self.rows.add(scroll)
        else:
            self.draw_keys(code,small)
        for child in self.rows.get_children():child.show_all()
        self.rows.show()
    def draw_keys(self,code,small):
        def row():
            r=box(False,3 if small else 6);r.set_homogeneous(True);self.rows.add(r);return r
        def key(r,title,value,kind='letter'):
            call=value if callable(value) else lambda:self.press(value)
            b=button(title,call,kind)
            if small:b.get_child().connect("size-allocate",fit_key_text)
            b.set_size_request(-1,max(36,min(56,(self.win.get_allocated_height()-240)//12)))
            r.add(b)
        if self.symbols:
            for line in ['1234567890','!@#$%^&*()','-_=+[]{}<>','?/:;,.~'+chr(96)+chr(92),chr(34)+chr(39)+'|']:
                r=row()
                for char in line:key(r,char,char)
                if line.endswith('|'):key(r,'⌫','back','tool')
        elif code=='t9':
            for i,letters in enumerate((('1','ABC','DEF'),('GHI','JKL','MNO'),('PQRS','TUV','WXYZ'))):
                r=row()
                for j,n in enumerate(letters):
                    d=str(i*3+j+1)
                    key(r,d+'   '+n if d!='1' else '1',d)
                key(r,*[('⌫','back','tool'),('0','0','tool'),('。','.','tool')][i])
        else:
            for i,keys in enumerate(ROWS):
                r=row()
                if i==3:key(r,'⇧',lambda:self.flip('shift'),'primary' if self.shift else 'tool')
                for n in keys:
                    text=self.mapped(n,self.shift,self.alt)
                    if not text:continue
                    display=text if self.shift or code not in ('us','zh','jp','kr') else text.upper()
                    if code=='kr':
                        display=JAMO.get(text,JAMO.get(text.lower(),display))
                    if text.startswith('dead'):display='◌'+text[4:]
                    elif unicodedata.combining(text[0]):display='◌'+text
                    key(r,display,text)
                if i==3:key(r,'⌫','back','tool')
        r=box(False,3 if small else 5);self.rows.add(r)
        def tool(title,fn,kind='tool',expand=False):
            b=button(title,fn,kind)
            b.set_size_request(38 if small else 68,42);r.pack_start(b,expand,True,0)
        if not self.secure:tool('中/英' if self.last=='zh' else 'EN ⇄',lambda:self.choose(self.last if self.ctrl.code=='us' else 'us'))
        tool('ABC' if self.symbols else '#+=',lambda:self.flip('symbols'))
        if not small:tool('Tab',lambda:self.edit('Tab'))
        if not self.symbols and not self.secure and code not in COMPOSING:
            tool('AltGr',lambda:self.flip('alt'),'primary' if self.alt else 'tool')
        tool('空格' if code in ('zh','t9') else 'Space',lambda:self.press('space'),'letter',True)
        tool('←',lambda:self.edit('Left'));tool('→',lambda:self.edit('Right'))
        tool('↵' if small else '回车  ↵',lambda:self.press('enter'),'primary')
    def insert(self,text):
        w=self.win.get_focus()
        if hasattr(w,"token_input"):return w.token_input(text)
        if isinstance(w,Gtk.Entry):
            w.delete_selection();pos=w.get_position()
            w.set_position(w.insert_text(text,pos))
        elif isinstance(w,Gtk.TextView):
            buf=w.get_buffer();buf.delete_selection(True,True);buf.insert_at_cursor(text)
        elif hasattr(w,'get_input_method_context'):
            w.get_input_method_context().emit('committed',text)
    def edit(self,k):
        if self.ctrl.preedit:self.clear()
        if k=='Tab':self.win.child_focus(Gtk.DirectionType.TAB_FORWARD);return
        w=self.win.get_focus()
        if not w:return
        if hasattr(w,"token_input"):return w.token_input("",k)
        if k=='Enter' and isinstance(w,Gtk.Entry):w.activate();return
        if k=='Backspace' and isinstance(w,(Gtk.Entry,Gtk.TextView)):w.emit('backspace');return
        keyval=Gdk.keyval_from_name({'Enter':'Return','Backspace':'BackSpace'}.get(k,k))
        display=self.win.get_display()
        entries=Gdk.Keymap.get_for_display(display).get_entries_for_keyval(keyval)
        if not entries[0]:return
        for typ in (Gdk.EventType.KEY_PRESS,Gdk.EventType.KEY_RELEASE):
            event=Gdk.Event.new(typ)
            event.window=w.get_window();event.keyval=keyval
            event.hardware_keycode=entries[1][0].keycode
            event.set_device(display.get_default_seat().get_keyboard())
            event.time=Gtk.get_current_event_time()
            self.win.propagate_key_event(event.key)
    def press(self,k):
        self.security(self.win.get_focus())
        if self.symbols and k not in ('space','enter','back'):
            self.insert(k)
        elif self.secure:
            if k in ('back','enter'):self.edit('Backspace' if k=='back' else 'Enter')
            elif k=='space':self.insert(' ')
            elif len(k)==1 and k.isascii():self.insert(k)
        else:
            try:text,edit=self.ctrl.key(k)
            except (OSError,ValueError):
                self.clear()
                self.choices.add(label('点墨启动失败，请重试','pre'));self.choices.show_all();return
            if text:self.insert(text)
            if edit:self.edit(edit)
            self.candidates()
        if self.shift or self.alt:
            self.shift=self.alt=False;self.redraw()
    def physical(self,win,event):
        key=Gdk.keyval_name(event.keyval)
        ctrl=bool(event.state&Gdk.ModifierType.CONTROL_MASK)
        if key=='F8':self.toggle();return True
        self.security(win.get_focus())
        if self.secure:return False
        if ctrl and key=='space':
            self.choose(self.last if self.ctrl.code=='us' else 'us');return True
        if self.menu:
            if key=='Escape':self.menu=False;self.redraw();return True
            return False
        if ctrl or event.state&(Gdk.ModifierType.MOD1_MASK|Gdk.ModifierType.SUPER_MASK):
            self.clear();return False
        w=win.get_focus()
        if not (isinstance(w,(Gtk.Entry,Gtk.TextView)) or hasattr(w,'get_input_method_context') or hasattr(w,'token_input')):return False
        c=self.ctrl
        if c.preedit or c.accent:
            if key in ('Escape','BackSpace','Return','KP_Enter','space'):
                self.press({'Escape':'clear','BackSpace':'back','space':'space'}.get(key,'enter'));return True
            if key in ('Page_Up','Page_Down'):
                page=c.page+(-1 if key=='Page_Up' else 1)
                if 0<=page and page*self.count<len(c.words):self.page(page-c.page)
                return True
            if key and key in '123456789' and c.code!='t9':
                index=c.page*self.count+int(key)-1
                if index<len(c.words):self.press('pick '+str(index));return True
            if key in ('Tab','Left','Right','Up','Down','Home','End','Delete'):self.clear()
        if c.code in ('us','id','my') or self.symbols:return False
        shift=bool(event.state&Gdk.ModifierType.SHIFT_MASK)
        alt=bool(event.state&Gdk.ModifierType.MOD5_MASK)
        text=self.mapped(event.hardware_keycode,shift,alt)
        if not text:return False
        if event.state&Gdk.ModifierType.LOCK_MASK and len(text)==1:text=text.swapcase()
        self.press(text);return True
