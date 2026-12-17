"""Local Linux launcher. The same verified shell entry owns all disk operations."""
from pathlib import Path
import contextlib, hmac, stat, os, re, runpy, shutil, signal, subprocess as sp, sys, tempfile, threading, time
ROOT=Path(__file__).resolve().parent
API=ROOT/'agentos'
ISO='AgentOS-0.16-H4.43p2-x86_64.iso'
DATA=Path(os.getenv('XDG_DATA_HOME') or Path.home()/'.local/share')
DISK=DATA/'AgentOS/host-0.14/installed-0.16-H4.43p2.qcow2'
RECEIVE=runpy.run_path(str(ROOT/'receive.py'))
def receiver(user,ip):
    # All sensitive bytes go to a private pipe, never to serial logs or argv.
    if sys.stdout.isatty() or not sys.stdout.buffer.writable():return 2
    def stop(*_):raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,stop)
    try:
        output=sys.stdout.buffer
        def show(payload,*_):
            image=sp.run(['qrencode','-t','PNG','-s','5','-m','4','-l','L','-o','-'],
                input=payload.encode('ascii'),stdout=sp.PIPE,stderr=sp.DEVNULL,timeout=6,check=True).stdout
            output.write(len(image).to_bytes(4,'big')+image)
            output.flush()
        kind,data,code=RECEIVE['receive'](ip,user,show)
        output.write(kind+code.encode('ascii')+data)
        output.flush()
        return 0
    except KeyboardInterrupt:return 3
    except TimeoutError:return 4
    except (OSError,ValueError,sp.SubprocessError):return 5

def add_menu():
    # No shell expansion and no replacing another application's existing registration.
    path=str(API)
    if not DATA.is_absolute() or re.search(r'[\x00-\x1f"\\$%'+chr(96)+']',path):
        raise ValueError('请将启动包放在不含特殊符号的目录中再添加。')
    content=('[Desktop Entry]\nVersion=1.0\nType=Application\nName=AgentOS\n'
        'Comment=打开 AgentOS 或从手机接续\nExec="'+path+'" --gui\nIcon='+str(ROOT/'app.svg')+
        '\nTerminal=false\nCategories=System;Emulator;\nStartupNotify=false\n').encode()
    folder=DATA/'applications'
    folder.mkdir(parents=True,exist_ok=True)
    dest=folder/'ren.agentos.Start.desktop'
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        stage=Path(tmp)/'new'
        stage.write_bytes(content)
        try:os.link(stage,dest)
        except FileExistsError:
            if dest.is_symlink() or not dest.is_file() or dest.stat().st_size!=len(content) or dest.read_bytes()!=content:
                raise ValueError('已有其他版本的菜单入口，未覆盖。请先在应用菜单管理器中移除旧入口。')

def media():
    hint=os.environ.get('AGENTOS_ISO')
    return next((str(p.absolute()) for p in ([Path(hint)] if hint else [ROOT/ISO,ROOT.parent/ISO]) if p.is_file()),'')
def address_list():
    result=[]
    try:
        rows=sp.check_output(['ip','-o','-4','addr','show','up','scope','global'],timeout=2,stderr=sp.DEVNULL,text=True)
        for line in rows.splitlines():
            cols=line.split()
            if len(cols)<4 or not cols[1].startswith(('en','eth','wl')):continue
            ip=cols[3].split('/')[0]
            if RECEIVE['local'](ip) and ip not in result:result.append(ip)
    except (OSError,sp.SubprocessError):pass
    return result
if __name__=='__main__' and sys.argv[1:2]==['--pipe']:
    if len(sys.argv)!=4 or not stat.S_ISFIFO(os.fstat(1).st_mode):sys.exit(2)
    sys.exit(receiver(sys.argv[2],sys.argv[3]))

def load_fonts():
    # Per-process fonts only, including hosts that have no Chinese typefaces installed.
    import ctypes
    fc=ctypes.CDLL('libfontconfig.so.1')
    fc.FcConfigGetCurrent.restype=ctypes.c_void_p
    fc.FcConfigAppFontAddFile.argtypes=[ctypes.c_void_p,ctypes.c_char_p]
    for face in ('MiSansVF.ttf','InterVariable.ttf'):
        if not fc.FcConfigAppFontAddFile(fc.FcConfigGetCurrent(),os.fsencode(ROOT/'type'/face)):
            raise OSError('字体加载失败')
try:load_fonts()
except (OSError,AttributeError):pass
import gi
gi.require_version('Gtk','3.0')
from gi.repository import Gtk,Gdk,GLib,GdkPixbuf,Pango

def css(w,*names):
    for x in names:w.get_style_context().add_class(x)
    return w
def box(horizontal=False,gap=10):
    return Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL if horizontal else Gtk.Orientation.VERTICAL,spacing=gap)
def put(row,*items):
    for w in items:row.pack_start(w,False,False,0)
    return row
def label(text,style='note'):
    w=css(Gtk.Label(label=text,xalign=0),style)
    w.set_line_wrap(True);w.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    w.set_max_width_chars(39)
    return w
def button(text,action,style='secondary'):
    w=css(Gtk.Button.new_with_label(text),style)
    w.connect('clicked',lambda *_:action())
    return w
def entry(text,hint):
    w=Gtk.Entry(text=text,placeholder_text=hint)
    w.get_accessible().set_name(hint)
    return w
def pair(a,b):
    row=box(True)
    row.set_homogeneous(True)
    return put(row,a,b)

class Window:
    def __init__(self):
        provider=Gtk.CssProvider()
        provider.load_from_path(str(ROOT/'portal.css'))
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(),provider,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.win=css(Gtk.Window(title='AgentOS'),'portal')
        self.win.set_icon_from_file(str(ROOT/'app.svg'))
        self.win.set_default_size(504,572)
        self.win.set_position(Gtk.WindowPosition.CENTER)
        self.win.connect('delete-event',self.close)
        self.win.connect('key-press-event',self.key)
        self.win.connect('destroy',lambda *_:Gtk.main_quit())
        sc=Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
        self.win.add(sc)
        self.root=box(gap=18)
        self.root.set_border_width(28)
        sc.add(self.root)
        self.sc=sc
        brand=box(True,11)
        logo=Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_scale(str(ROOT/'mark.svg'),32,32,True))
        put(brand,logo,label('AgentOS','brand'))
        brand.pack_end(label('0.16  ·  H4.43p2','badge'),False,False,0)
        put(self.root,brand)
        self.body=box(gap=13)
        put(self.root,self.body)
        self.iso=media()
        self.user='';self.ip=''
        self.worker=None;self.received=None;self.generation=0
        self.phase='';self.home()
    def clear(self,phase):
        self.generation+=1
        self.phase=phase
        self.received=None
        if self.worker is not None:
            if self.worker.poll() is None:self.worker.terminate()
            self.worker=None
        for widget in self.body.get_children():widget.destroy()
        self.sc.get_vadjustment().set_value(0)
    def show(self,focus=None):
        self.win.show_all()
        if focus is not None:focus.grab_focus()
    def close(self,*_):
        if self.phase=='running':
            self.status.set_text('请先在虚拟机里关机。' if not self.installing else '正在写入新磁盘，请等安装结束。')
            return True
        self.clear('exit')
        return False
    def key(self,win,event):
        if event.keyval==Gdk.KEY_Escape and self.phase not in ('home','running'):
            self.home('已取消。没有启动虚拟机。')
            return True
        return False
    def heading(self,title,subtitle):
        put(self.body,label(title,'heading'),label(subtitle))
    def card(self):
        c=css(box(gap=7),'card')
        put(self.body,c)
        return c
    def shortcut(self):
        try:add_menu()
        except (ValueError,OSError) as e:self.notice.set_text(str(e) if isinstance(e,ValueError) else '无法写入当前账户的应用菜单。')
        else:self.notice.set_text('已添加。下次在应用菜单中搜索 AgentOS 即可打开。请保留此启动包的位置。')
    def home(self,notice=''):
        self.clear('home')
        if os.path.lexists(DISK):
            self.heading('准备就绪' if notice.startswith('安装完成') else '欢迎回来','启动你的对话桌面，或把手机上的任务交给这台电脑。')
            c=self.card()
            put(c,label('个人桌面','strong'),label('Linux  ·  x86_64     /     登录后进入自己的工作区'))
            main=button('启动 AgentOS',lambda:self.run([]),'primary')
            put(self.body,main,button('从手机接续',self.form))
        else:
            self.heading('开始使用 AgentOS','先试用桌面，或安装后创建本地账户。无需准备模型。')
            c=self.card()
            f=label(Path(self.iso).name if self.iso else '请选择 H4.43p2 安装镜像','strong')
            f.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            if self.iso:f.set_tooltip_text(self.iso)
            put(c,label('安装镜像','caption'),f,button('更换镜像' if self.iso else '选择 ISO 文件',self.browse,'link'))
            main=button('安装到虚拟盘',self.review,'primary')
            trial=button('仅试用',lambda:self.run(['--try']))
            for b in (main,trial):b.set_sensitive(bool(self.iso))
            put(self.body,pair(trial,main),label('试用无需登录个人盘。关闭后不保留本次内容。'))
        self.notice=label(notice,'message')
        put(self.body,button('添加到本机应用菜单',self.shortcut,'link'),self.notice)
        self.show(main)
    def browse(self):
        widget=Gtk.FileChooserNative.new('选择 AgentOS 安装镜像',self.win,Gtk.FileChooserAction.OPEN,'选择','取消')
        filt=Gtk.FileFilter();filt.set_name('ISO');filt.add_pattern('*.iso');filt.add_pattern('*.ISO')
        widget.add_filter(filt)
        if widget.run()==Gtk.ResponseType.ACCEPT:
            self.iso=widget.get_filename() or self.iso
        widget.destroy()
        self.home()
    def review(self):
        self.clear('review')
        self.heading('安装到新的虚拟盘','系统会先核对镜像，再为当前 Linux 用户创建个人盘。安装完成后即可启动并创建账户。')
        c=self.card()
        put(c,label('16 GiB  ·  按使用量占用空间','strong'),label('安装需至少 8 GiB 可用空间。不会分区或格式化你的电脑硬盘，也不会覆盖已有个人盘。'),label(str(DISK).replace(str(Path.home()),"~",1),'path'))
        put(self.body,pair(button('返回',self.home),button('确认安装',lambda:self.run(['--install','--headless']),'primary')))
        self.show()
    def form(self,notice=''):
        self.clear('form')
        self.heading('从手机接续','请将两台设备接入同一可信局域网。每次只接收一份网页比较草稿或一组已确认的票据。')
        self.account=entry(self.user,'已创建的 AgentOS 用户名')
        self.account.set_max_length(64)
        self.addr=Gtk.ComboBoxText.new_with_entry()
        addresses=address_list()
        for x in addresses:self.addr.append_text(x)
        ip=self.addr.get_child()
        ip.set_placeholder_text('输入手机可访问的本机 IPv4')
        ip.get_accessible().set_name('局域网 IPv4')
        ip.set_text(self.ip or (addresses[0] if len(addresses)==1 else ''))
        self.account.connect('activate',lambda *_:ip.grab_focus())
        ip.connect('activate',lambda *_:self.listen())
        put(self.body,label('接收账户','strong'),self.account,label('电脑的局域网地址','strong'),self.addr,
            label('请核对用户名。接收后需要登录此账户，拼写错误会导致无法接续。'))
        self.notice=label(notice,'message')
        for field in (ip,self.account):
            field.connect('changed',lambda *_:self.notice.set_text(''))
        put(self.body,pair(button('返回',self.home),button('显示接收码',self.listen,'primary')),self.notice)
        self.show(self.account)
    def listen(self):
        user=self.account.get_text().strip()
        ip=self.addr.get_child().get_text().strip()
        if not re.fullmatch('[a-z][a-z0-9_-]{0,23}',user):
            self.notice.set_text('用户名请用小写字母开头，最多 24 位，可包含数字、下划线和短横线。');return
        if not RECEIVE['local'](ip):
            self.notice.set_text('请选择或输入本机私有 IPv4 地址。');return
        if not DISK.is_file() or DISK.is_symlink():self.home('没有可用的个人盘。');return
        try:
            parent,item=DISK.parent.lstat(),DISK.lstat()
            if not stat.S_ISDIR(parent.st_mode) or stat.S_IMODE(parent.st_mode)!=0o700 or parent.st_uid!=os.getuid() or item.st_uid!=os.getuid() or not item.st_size or not os.access(DISK,os.W_OK):
                self.home('请先检查个人盘位置和账户权限。未开启接收。');return
        except OSError:self.home('无法读取个人盘。未开启接收。');return
        missing=[n for n in ('qrencode','openssl','qemu-system-x86_64') if not shutil.which(n)]
        if missing:self.notice.set_text('缺少 '+', '.join(missing));return
        self.user,self.ip=user,ip
        self.clear('waiting')
        self.heading('用手机扫描接收码','打开 Mobile 08，在「比网页 → 在电脑上继续」或「拍票据」中选择「扫码直传」。')
        self.code_image=Gtk.Image()
        self.timer=label('正在生成接收码…','strong')
        put(self.body,self.code_image,label(user+'   ·   '+ip,'caption'),self.timer,
            button('取消接收',lambda:self.form('已取消。需要时可生成新的接收码。')))
        self.show()
        try:
            self.worker=sp.Popen([sys.executable,'-IB',__file__,'--pipe',user,ip],stdin=sp.DEVNULL,
                stdout=sp.PIPE,stderr=sp.DEVNULL,close_fds=True)
        except OSError:self.form('接收服务未能启动。');return
        threading.Thread(target=self.collect,args=(self.worker,self.generation),daemon=True).start()
    def collect(self,child,ticket):
        try:
            with child.stdout as stream:
                count=int.from_bytes(stream.read(4),'big')
                if not 0<count<=65536:raise ValueError()
                png=stream.read(count)
                GLib.idle_add(self.display_qr,ticket,png)
                block=stream.read(RECEIVE['LIMIT']+8)
                if child.wait(timeout=5)!=0 or len(block)<9 or len(block)>RECEIVE['LIMIT']+7:raise ValueError()
                if block[:1] not in (b'C',b'R') or not block[1:7].isdigit():raise ValueError()
                GLib.idle_add(self.approve,ticket,block,time.monotonic()+90)
        except (OSError,ValueError,sp.SubprocessError):
            if child.poll() is None:child.terminate()
            child.wait()
            GLib.idle_add(self.failed,ticket,child.returncode)
    def failed(self,ticket,rc):
        if ticket==self.generation:
            self.form('接收码已过期，请重试。' if rc==4 else '未能接收，请检查本机地址和网络，再生成接收码。')
    def countdown(self,seconds,what):
        ticket=self.generation
        deadline=time.monotonic()+seconds
        def update():
            if ticket!=self.generation:return False
            remain=max(0,int(deadline-time.monotonic()+0.99))
            if not remain:
                self.form('已超时，本次接收已取消。未启动虚拟机。')
                return False
            self.timer.set_text(f'{what}   ·   {remain//60}:{remain%60:02d}')
            return True
        update()
        GLib.timeout_add(500,update)
    def display_qr(self,ticket,png):
        if ticket!=self.generation:return
        try:
            loader=GdkPixbuf.PixbufLoader.new_with_type('png')
            loader.write(png);loader.close()
            self.code_image.set_from_pixbuf(loader.get_pixbuf())
            self.countdown(180,'等待手机确认发送')
        except GLib.Error:self.form('接收码显示失败，请重试。')
    def approve(self,ticket,block,deadline):
        if ticket!=self.generation:return
        self.clear('approve')
        self.received=block
        self.deadline=deadline
        name='网页比较草稿' if block[:1]==b'C' else '票据包'
        self.heading('核对本次接收','内容已到本机内存。输入手机显示的六位确认码，再启动并登录接收账户。取消后本次内容会丢弃。')
        put(self.card(),label(name+'   ·   '+format(len(block)-7,',')+' 字节','strong'),label('仅交给   '+self.user+'   ·   '+self.ip))
        self.pin=entry('','六位确认码')
        self.pin.set_input_purpose(Gtk.InputPurpose.PIN)
        self.pin.set_visibility(False);self.pin.set_max_length(6);self.pin.set_alignment(.5)
        self.pin.connect('activate',lambda *_:self.submit())
        self.timer=label('','caption')
        put(self.body,self.pin,self.timer,pair(button('取消',lambda:self.home('已取消，没有交给虚拟机。')),button('确认并启动',self.submit,'primary')))
        self.show(self.pin)
        self.countdown(90,'等待确认')
    def submit(self):
        if self.phase!='approve':return
        code=self.pin.get_text().encode()
        self.pin.set_text('')
        if time.monotonic()>=self.deadline or not hmac.compare_digest(code,self.received[1:7]):
            self.form('确认码不匹配或已超时。内容已丢弃，请重新接收。');return
        self.run([],self.received)
    def run(self,args,block=None):
        self.clear('running')
        self.installing='--install' in args
        self.heading('正在安装' if self.installing else '正在启动 AgentOS',
            '首次安装可能需要几分钟。请保持窗口打开。' if self.installing else '虚拟机将在独立窗口打开。请在系统中关机，退出后回到这里。')
        spin=Gtk.Spinner();spin.set_size_request(36,36);spin.start()
        self.status=label('正在核对启动包…','strong')
        put(self.card(),spin,self.status)
        self.show()
        threading.Thread(target=self.launch,args=(args,block),daemon=True).start()
    def progress(self,text):
        if self.phase=='running':self.status.set_text(text)
    def launch(self,args,block):
        env=dict(os.environ)
        if self.iso:env['AGENTOS_ISO']=self.iso
        try:
            with contextlib.ExitStack() as stack:
                if block:
                    folder=Path(stack.enter_context(tempfile.TemporaryDirectory(dir='/dev/shm',prefix='agentos-incoming-')))
                    plan=block[:1]==b'C'
                    path=folder/('phone.agentos-compare.json' if plan else 'phone.agentos.zip')
                    path.write_bytes(memoryview(block)[7:])
                    args=['--compare' if plan else '--receipts',self.user,str(path)]
                    block=None
                problem=''
                with sp.Popen([str(API),*args],cwd=ROOT,env=env,stdin=sp.DEVNULL,
                              stdout=sp.PIPE,stderr=sp.STDOUT) as proc:
                    for raw in iter(lambda:proc.stdout.readline(8192),b''):
                        line=raw.decode('utf-8','replace').strip()
                        if line.startswith('AgentOS | stage '):
                            phase=line.split()[-1]
                            if phase in STAGES:GLib.idle_add(self.progress,STAGES[phase])
                        elif line.startswith('AgentOS · ') and not problem:
                            problem=line[len('AgentOS · '):180]
                        elif line.startswith('AgentOS | welcome ready'):
                            GLib.idle_add(self.progress,'请切换到虚拟机窗口登录。')
                        elif 'write' in line.lower() and 'lock' in line.lower():
                            problem='个人盘正在使用，请先关闭其他虚拟机窗口。'
                    rc=proc.wait()
                if rc:message=problem or '未能完成操作，请检查虚拟机组件、可用空间和个人盘。'
                elif self.installing:message='安装完成。启动后按提示创建你的第一个账户。'
                else:message='虚拟机已退出。'
        except OSError:message='无法启动，请检查启动包位置、内存空间和文件权限。'
        GLib.idle_add(self.home,message)

STAGES={'verify':'正在校验 ISO 安装镜像','unpack':'正在读取系统文件','disk':'正在创建个人盘','check':'正在检查文件系统和磁盘'}
if __name__=='__main__':
    os.umask(0o077)
    if not Gtk.init_check()[0]:sys.exit('AgentOS · 未找到图形显示。')
    session=Window()
    Gtk.main()
