"""Session controls outside of the web page and of the nested X display."""
import os
import shutil,threading
import time
from functools import lru_cache
from pathlib import Path
from gi.repository import Pango, Gtk, GLib, GdkPixbuf, Gdk
import dianmo
import battery
import network

HERE=Path(__file__).resolve().parent
ICONS={
 'bluetooth':'M6 7l12 10-6 5V2l6 5L6 17',
 'processor':'M7 5h10q2 0 2 2v10q0 2-2 2H7q-2 0-2-2V7q0-2 2-2ZM9 9h6v6H9ZM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3M19 9h3m-3 6h3',
 'web':'M2 12a10 10 0 1 0 20 0a10 10 0 1 0-20 0M2 12h20M12 2q-9 10 0 20q9-10 0-20',
 'keyboard':'M4 5h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V7q0-2 2-2ZM6 9h.1M10 9h.1M14 9h.1M18 9h.1M6 12h.1M10 12h.1M14 12h.1M18 12h.1M8 15h8',
 'wifi':'M2 8q10-8 20 0M5 12q7-6 14 0M8 16q4-4 8 0M12 19h.1',
 'wired':'M5 3h14q2 0 2 2v10q0 2-2 2H5q-2 0-2-2V5q0-2 2-2ZM8 21h8M12 17v4M8 10h8m-3-3 3 3-3 3',
 'reachable':'M21 11a9 9 0 1 1-5-7M3 12h8M12 3q-8 9 0 18 3-3 3.5-6M14 8l2.5 2.5L22 5',
 'unverified':'M21 11a9 9 0 1 0-7 9.75M3 12h11M12 3q-8 9 0 18M12 3q3 3 3.5 6M19 14v3.5M19 21h.1',
 'offline':'M2 8q1-.9 3-1.8M9 5q7-1 13 3M5 12q1.5-1.5 4-2M14 10q3 .5 5 2M8 16q4-4 8 0M12 19h.1M3 3l18 18',
 'audio':'M3 9h4l5-4v14l-5-4H3ZM16 9q3 3 0 6M19 6q5 6 0 12',
 'quiet':'M3 9h4l5-4v14l-5-4H3ZM16 9q3 3 0 6',
 'music':'M9 17V5l11-2v12M9 9l11-2M9 17c0 4-7 5-7 1s7-5 7-1Zm11-2c0 4-7 5-7 1s7-5 7-1Z',
 'mute':'M3 9h4l5-4v14l-5-4H3ZM16 10l5 5m-5 0 5-5',
 'tune':'M3 7h3m6 0h9M3 17h9m6 0h3M12 7a3 3 0 1 1-6 0 3 3 0 1 1 6 0Zm6 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z',
 'moon':'M20.8 14A9 9 0 0 1 10 3.2 9 9 0 1 0 20.8 14Z',
 'sun':'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0ZM12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5',
 'window':'M4 4h16q2 0 2 2v12q0 2-2 2H4q-2 0-2-2V6q0-2 2-2ZM2 9h20M9 9v11',
 'chat':'M12 3a9 9 0 1 1-5 16.5L3 21l1.3-4.3A9 9 0 0 1 12 3ZM8 12h.1m4 0h.1m4 0h.1',
 'mic':'M9 6a3 3 0 1 1 6 0v6a3 3 0 1 1-6 0ZM5 11a7 7 0 0 0 14 0M12 18v3',
 'power':'M12 2v10M7 5a9 9 0 1 0 10 0',
 'switch':'M3 8h17l-4-4M21 16H4l4 4',
}
CSS=b'''
.androidview,.androidoptions,.androidbar {background:#fff;color:#17233c;}
.androidbar {border-bottom:1px solid #e6eaf2;padding:5px 14px;}
.androidbar.compact {padding:5px 6px;}
.androidoptions {padding:6px;border:1px solid #e1e6f0;border-radius:17px;}
.androidview label,.androidoptions label {font:500 14px "Inter Variable","MiSans VF","Noto Sans CJK SC",sans-serif;color:inherit;}
.androidbar .appname,.androidview .state-title {font-size:16px;font-weight:600;}
.androidbar .clone {font-size:12px;font-weight:600;padding:2px 6px;border-radius:6px;background:#eaf0ff;color:#3155bd;}
.androidview button,.androidoptions button {background:transparent;color:#28334b;border:0;padding:0 10px;min-height:44px;min-width:24px;box-shadow:none;text-shadow:none;border-radius:11px;outline-offset:-3px;outline-width:0;-gtk-outline-radius:9px;}
.androidoptions button {min-width:174px;padding:9px 12px;}
.androidoptions .detail,.androidview .detail {font-size:13px;font-weight:400;color:#586782;}
.androidbar .chat {color:#3058df;}
.androidbar.compact button,.androidbar button.options {min-width:44px;padding:0;}
.androidview button:hover,.androidoptions button:hover {background:#f0f4fc;}
.androidview button:active,.androidview button:checked,.androidoptions button:active {background:#e4ebfc;}
.androidview button:focus,.androidoptions button:focus {outline:2px solid #4267e7;}
.androidview button:disabled {opacity:.38;}
.androidview .retry {color:white;background:#2e56db;padding:0 22px;}
.androidview .retry:hover {background:#2245c9;}
.androidview .retry:active {background:#1839a1;}
.androidview .retry:focus {outline:2px solid white;}
.androidview spinner {color:#315bed;}
.androidview button.cancel-open {background:#edf2ff;color:#284bc4;padding:0 20px;}
.androidview button.cancel-open:hover {background:#e0e9ff;}
.androidview button.cancel-open:active {background:#d3e1ff;}
.androidview.night button.cancel-open {background:#29395d;color:#c9d8ff;}
.androidview.night button.cancel-open:hover {background:#364975;}
.androidview.night,.androidbar.night,.androidoptions.night {background:#191d27;color:#eef3ff;border-color:#313744;}
.androidview.night button,.androidoptions.night button {color:#e6ebf9;}
.androidview.night .chat,.androidview.night spinner {color:#99b6ff;}
.androidview.night .clone {background:#27375c;color:#c2d4ff;}
.androidoptions.night .detail,.androidview.night .detail {color:#bec9e1;}
.androidview.night button:hover,.androidoptions.night button:hover {background:#2c3448;}
.androidview.night button:active,.androidview.night button:checked,.androidoptions.night button:active {background:#37445f;}
.androidview.night button:focus,.androidoptions.night button:focus {outline-color:#99b6ff;}
.androidview.night .retry {color:#142245;background:#a2bbff;}
.androidview.night .retry:hover {background:#c2d4ff;}
.androidview.night .retry:active {background:#83a6ff;}
.webbar,.weboptions,.webnotice {background:#fff;color:#17233c;font:500 14px "Inter Variable","MiSans VF","Noto Sans CJK SC",sans-serif;}
.webbar {border-bottom:1px solid #e6eaf2;padding:5px 10px;}
.webbar.compact {padding:5px 4px;}
.weboptions {padding:6px;border:1px solid #e1e6f0;border-radius:17px;}
.webbar label,.weboptions label,.webnotice label {color:inherit;font:inherit;}
.weboptions .detail {font-size:13px;font-weight:400;color:#586782;}
.weboptions .question {font-size:16px;font-weight:600;}
.webbar button,.weboptions button,.webnotice button {background:transparent;color:inherit;border:0;padding:0;min-height:44px;min-width:44px;box-shadow:none;text-shadow:none;border-radius:11px;outline-offset:-3px;outline-width:0;-gtk-outline-radius:9px;}
.weboptions button,.webnotice button {padding:6px 10px;}
.webbar button.chat,.webnotice button {color:#3058df;}
.webbar .instance {color:#3155bd;background:#ebf1ff;border-radius:7px;padding:2px 5px;font-size:12px;}
.webbar button:hover,.weboptions button:hover,.webnotice button:hover {background:#eef3fc;}
.webbar button:active,.webbar button:checked,.weboptions button:active {background:#e1e9fc;}
.webbar button:focus,.weboptions button:focus,.webnotice button:focus {outline:2px solid #4267e7;}
.webbar button:disabled,.weboptions button:disabled {opacity:.36;}
.webbar entry {background:#f1f4fa;border:1px solid transparent;min-height:36px;min-width:12px;padding:0 10px;border-radius:12px;box-shadow:none;caret-color:#315bed;color:#273650;font:400 14px "Inter Variable","MiSans VF","Noto Sans CJK SC",sans-serif;}
.webbar entry:focus {border-color:#5276e8;background:#fff;}
.webbar entry selection {background:#cbdcff;color:#17233c;}
.webnotice {padding:8px;background:#fbfcff;color:#54647d;}
.webnotice .heading {font-size:20px;font-weight:600;color:#17233c;}
.webnotice button {background:#eaf0ff;padding:0 16px;min-width:66px;}
.webnotice button:hover {background:#dee8ff;}
.webnotice button.primary {background:#3058df;color:white;}
.webnotice button.primary:hover {background:#2245c9;}
.webnotice.night .heading {color:#f1f5ff;}
.webnotice.night button {background:#2c3955;color:#bed0ff;}
.webnotice.night button.primary {background:#a2bbff;color:#142245;}
.webnotice.night button.primary:hover {background:#c2d4ff;}
.weboptions .danger {color:#a52335;}
.weboptions .accept {background:#315bed;color:white;}
.weboptions .accept:hover {background:#2048cf;}
.weboptions .accept.danger {background:#b62639;color:white;}
.weboptions .accept.danger:hover {background:#9e182d;}
.webbar.night,.weboptions.night,.webnotice.night {background:#191d27;color:#edf2ff;border-color:#313744;}
.weboptions.night .detail {color:#bdc9df;}
.webbar.night entry {background:#282f40;color:#edf2ff;caret-color:#acc3ff;}
.webbar.night entry:focus {border-color:#99b6ff;}
.webbar.night button.chat,.webnotice.night button {color:#a6c1ff;}
.webbar.night .instance {background:#27375c;color:#c2d4ff;}
.weboptions.night button.danger {color:#ffaab3;}
.webbar.night button:hover,.webbar.night button:checked,.weboptions.night button:hover,.webnotice.night button:hover {background:#323d54;}
.webbar.night button:focus,.weboptions.night button:focus {outline-color:#99b6ff;}
.weboptions.night .accept.danger {background:#ffacb7;color:#3e1020;}
.weboptions.night .accept.danger:hover {background:#ffc5cc;}
.statusbar,.quick {background:#fafbfe;color:#202942;font:13px "Inter Variable","MiSans VF","Noto Sans","Noto Sans CJK SC",sans-serif;}
.statusbar{border-bottom:1px solid #e7eaf1;padding:2px 12px;}
.statusbar button,.quick button{background:transparent;color:inherit;border:none;box-shadow:none;text-shadow:none;border-radius:9px;min-width:0;min-height:34px;padding:0 9px;}
.statusbar label,.quick label{color:inherit;font:500 13px "Inter Variable","MiSans VF","Noto Sans","Noto Sans CJK SC",sans-serif;}
.statusbar .context{color:#606b81;padding-left:13px;border-left:1px solid #dce1eb;}
.statusbar button:hover,.quick button:hover,.statusbar button:active{background:#e9eef8;}
.statusbar .lang{background:#e9eef8;border-radius:6px;padding:2px 6px;font-size:12px;}
.statusbar.compact button{padding:0 5px;}
.statusbar button.meter{padding:0 5px;}
.statusbar button.compute{margin-left:10px;padding:0 8px;outline-offset:-3px;-gtk-outline-radius:9px;}
.statusbar button.compute label{font-size:12px;font-weight:600;}
.statusbar button.compute:focus{outline:2px solid #4267e7;}
.statusbar .compute .signal{background:#2c70ea;border-radius:4px;min-height:7px;min-width:7px;}
.statusbar .compute.idle .signal{background:#8993a7;}
.statusbar .compute.pending .signal{background:#cc7909;}
.statusbar .compute.failed .signal{background:#dc3b53;}
.night.statusbar .compute .signal{box-shadow:inset 0 0 0 1px rgba(255,255,255,.24);}
.quick .model-name{font-weight:600;}
.quick button.compute{padding:7px 13px;}
.quick button.compute .secondary{font-size:12px;font-weight:400;}
.statusbar .rec{color:#da334e;}
.quick {border:1px solid #e5e9f3;border-radius:20px;padding:12px;}
.quick button{background:#eef2fa;min-height:44px;padding:0 12px;border-radius:13px;}
.quick .title {font-size:17px;font-weight:700;}
.quick .secondary{font-size:12px;color:#64708b;}
.quick .vol{background:#eef2fa;border-radius:13px;padding:6px;}
.quick scale trough{min-height:5px;background:#cfd7eb;border:0;}
.quick scale highlight{background:#315bed;border-radius:5px;}
.quick scale slider{background:white;border:1px solid #cfd8ef;min-width:16px;min-height:16px;}
.quick button:hover{background:#dfe8fc;}
.night.statusbar,.night.quick,.dm.night{background:#191d27;border-color:#313744;color:#edf1fc;}
.night.statusbar .context,.night.quick .secondary{color:#bec9e1;border-color:#394050;}
.night.statusbar .lang,.night.quick button,.night.quick .vol,.dm.night button{background:#2c3343;border-color:#3f495b;box-shadow:none;}
.night.statusbar button:hover,.night.quick button:hover,.dm.night button:hover{background:#3d4861;}
.dm.night label,.dm.night button label{color:#edf1fc;}
.dm.night button.primary{background:#315bed;}
.statusbar button.resume {background:#ebf1ff;color:#244bc1;margin-left:8px;outline-offset:-3px;-gtk-outline-radius:8px;}
.statusbar button.resume:hover {background:#dfe9ff;}
.statusbar button.resume:active {background:#d0dfff;}
.statusbar button.resume:focus {outline:2px solid #4267e7;}
.night.statusbar button.resume {background:#27375c;color:#c2d4ff;}
.night.statusbar button.resume:hover {background:#334877;}
.night.statusbar button.resume:active {background:#3b5489;}
.night.statusbar button.resume:focus {outline-color:#99b6ff;}
'''
@lru_cache(maxsize=110)
def icon(name,dark,scale):
    color='#ed4760' if name=='record' else '#eef3ff' if dark else '#28334b'
    path=ICONS['mic' if name=='record' else name]
    loader=GdkPixbuf.PixbufLoader.new_with_type('svg')
    loader.set_size(19*scale,19*scale)
    loader.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{path}" stroke="{color}" fill="none" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"/></svg>'.encode())
    loader.close()
    return loader.get_pixbuf()

def text(path):
    try:return path.read_text().strip()
    except OSError:return ''

def network_link(sys=Path('/sys')):
    active=[p for p in (sys/'class/net').glob('*') if p.name!='lo' and text(p/'operstate')=='up']
    link='wifi' if any((p/'wireless').is_dir() for p in active) else 'wired' if active else 'offline'
    return link

def devices(sys=Path('/sys')):
    reading=battery.read(sys)
    value=reading.label+(' +' if reading.status=='正在充电' else '') if reading else ''
    return network_link(sys),value

def resources():
    entries={r.split(':')[0]:int(r.split()[1]) for r in text(Path('/proc/meminfo')).splitlines() if r.startswith(('MemAvailable:','MemTotal:'))}
    mem=entries.get('MemAvailable')
    free=shutil.disk_usage(Path.home()).free/2**30
    return (f'可用内存 {mem/2**20:.1f} GiB   ·   ' if mem is not None else '')+f'可用磁盘 {free:.1f} GiB'

def style(w,cls):
    w.get_style_context().add_class(cls)
    return w

def visible(w,v):
    w.set_no_show_all(True)
    w.set_visible(bool(v))

def model_info(data,host):
    """Describe the service available for new requests, independent of the selected chat provider."""
    if not isinstance(data,dict) or not data:return None
    owner='主机' if host else '本机'
    def detail(short,info,style='idle'):
        return owner+' '+short,owner+'对话服务'+(' · '+short if short in ('CUDA','Vulkan') else ''),info,style
    if data.get('disconnected'):return detail('已断开','请检查个人电脑上的启动器','failed')
    if data.get('stopped'):return detail('已停止','请在模型设置中重新启用对话','failed')
    if data.get('sleeping'):return detail('休眠','已释放内存，收到消息后唤醒')
    if data.get('loading'):return detail('加载中','正在加载对话模型','pending')
    if data.get('waking'):
        if '恢复' in str(data.get('reason','')):return detail('恢复中','正在重新启动推理服务','pending')
        return detail('唤醒中','正在检查可用的设备','pending')
    api=data.get('backend')
    layers=data.get('layers')
    if api in ('cuda','vulkan'):
        if not (isinstance(layers,(list,tuple)) and len(layers)==2 and all(type(n)==int for n in layers) and 0<layers[0]<=layers[1]):
            return detail('确认中','正在确认模型加载情况','pending')
        name='CUDA' if api=='cuda' else 'Vulkan'
        card=''.join(c for c in str(data.get('device') or 'GPU') if c.isprintable())[:96]
        return detail(name,f'{card} · {layers[0]}/{layers[1]} 层','ready')
    if api!='cpu':return None
    if data.get('preparing') or data.get('warmingBackend'):
        name='Vulkan' if data.get('warmingBackend')=='vulkan' else 'CUDA'
        return detail('CPU','CPU 运行中 · 正在准备 '+name,'pending')
    reason=str(data.get('reason',''))
    if '显卡推理进程已退出' in reason:return detail('CPU','显卡进程退出 · 已切换到 CPU','pending')
    if '本机推理进程已恢复' in reason:return detail('CPU','CPU 运行中 · 对话服务已恢复','ready')
    if '显存不足' in reason:return detail('CPU','显存不足 · 使用 CPU','pending')
    return detail('CPU','使用 CPU 处理本地对话','ready')

class StatusRow(Gtk.Box):
    # Let a smaller screen allocate the row before its desktop labels collapse.
    def do_get_preferred_width(self):
        minimum,natural=Gtk.Box.do_get_preferred_width(self)
        return min(minimum,300),natural

class QuickLevel:
    """One GTK row. One in-flight request per device, with last-drag-wins coalescing."""
    def __init__(self,bar,light):
        self.bar,self.light=bar,light
        self.name=None
        self.busy=self.muted=False
        self.delay=0
        self.pending={}
        self.box=style(Gtk.Box(spacing=5),'vol')
        self.icon=bar.picture('sun' if light else 'audio')
        self.action=bar.button('打开显示设置' if light else '输出静音或恢复',self.click,self.icon)
        self.box.add(self.action)
        self.box.add(Gtk.Label(label='亮度' if light else '系统'))
        self.scale=Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,int(light),100,1)
        self.scale.set_draw_value(False)
        self.scale.get_accessible().set_name('屏幕亮度' if light else '系统输出音量')
        self.changed=self.scale.connect('value-changed',self.slide)
        self.box.pack_start(self.scale,True,True,0)
        self.label=Gtk.Label(label='…')
        self.label.set_width_chars(5)
        self.box.add(self.label)
        self.box.show_all()
        visible(self.box,False)

    def click(self):
        if self.light:self.bar.dispatch('panel','display')
        elif self.name:
            self.action.set_sensitive(False)
            self.pending['mute']=not self.muted
            self.refresh()

    def slide(self,slider):
        if not self.name:return
        value=round(slider.get_value())
        self.label.set_text(str(value)+'%')
        self.pending['brightness' if self.light else 'level']=value
        if self.delay:GLib.source_remove(self.delay)
        self.delay=GLib.timeout_add(90,self.commit)

    def commit(self):
        self.delay=0
        self.refresh()
        return False

    def refresh(self):
        if self.bar.disposed or self.delay or self.busy:return
        self.busy=True
        changes,self.pending=self.pending,{}
        generation=self.bar.generation
        name=self.name
        def worker():
            import device_center as devices
            try:
                data=devices.quick(self.light,name,changes)
                error=''
            except (OSError,ValueError):
                data=None
                error=('亮度' if self.light else '音量')+'未能更新，请检查设备'
            GLib.idle_add(self.complete,generation,data,error)
        threading.Thread(target=worker,daemon=True).start()

    def complete(self,generation,item,error):
        self.busy=False
        if self.bar.disposed:return
        if self.pending or generation!=self.bar.generation:
            self.refresh()
            return
        if not self.light:self.bar.system_audio(item)
        if error and self.bar.pop.get_visible():
            self.bar.warning.set_text(error)
            visible(self.bar.warning,True)
        self.name=item['name'] if item else None
        visible(self.box,item)
        if not item:return
        value=item['percent']
        self.muted=item.get('muted',False)
        self.action.set_sensitive(True)
        self.scale.set_tooltip_text(item.get('label',self.name))
        self.label.set_text(str(value)+'%')
        self.scale.handler_block(self.changed)
        self.scale.set_value(value)
        self.scale.handler_unblock(self.changed)
        if not self.light:
            self.bar.paint(self.icon,self.bar.pictures[self.bar.speaker])
            title='恢复系统声音' if self.muted else '系统静音'
            self.action.set_tooltip_text(title)
            self.action.get_accessible().set_name(title)
            self.label.set_text('静音' if self.muted else str(value)+'%')


class Status:
    def __init__(self,desk):
        self.desk=desk
        self.k=desk.keyboard
        self.dialog=False
        self.dark=self.recording=self.living=False
        self.context='智能桌面'
        self.level=80
        self.restore=80
        self.pictures={}
        self.bar=style(StatusRow(spacing=0),'statusbar')
        css=Gtk.CssProvider()
        css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(desk.win.get_screen(),css,920)
        self.css=css
        self.brand=Gtk.Image()
        self.home=self.button('返回对话',lambda:self.dispatch('panel','agent'),self.brand)
        self.bar.add(self.home)
        self.place=style(Gtk.Label(),'context')
        self.place.set_margin_start(7)
        self.place.set_valign(Gtk.Align.CENTER)
        self.bar.add(self.place)
        self.disposed=False
        self.generation=0
        self.model=None
        self.engine_label=Gtk.Label()
        dot=style(Gtk.Box(),'signal')
        dot.set_valign(Gtk.Align.CENTER)
        self.engine=style(self.button('对话服务',lambda:self.dispatch('panel','compute'),dot,self.engine_label),'compute')
        self.bar.add(self.engine)
        self.web_label=Gtk.Label(label='继续浏览')
        self.web_label.set_no_show_all(True)
        self.web=style(self.button('继续浏览网页',desk.resume_browser,self.picture('web'),self.web_label),'resume')
        self.bar.add(self.web)
        self.resume_icon,self.resume_text=Gtk.Image(),Gtk.Label()
        self.resume=style(self.button('继续使用应用',self.continue_app,self.resume_icon,self.resume_text),'resume')
        self.bar.add(self.resume)
        self.bar.pack_start(Gtk.Box(),True,True,0)
        self.mic=self.button('录音中，点击结束',lambda:self.dispatch('dictation','finish'),self.picture('record'))
        self.bar.add(self.mic)
        self.code=style(Gtk.Label(),'lang')
        self.code.set_valign(Gtk.Align.CENTER)
        self.lang=self.button('切换输入法  Ctrl + Space',self.k.languages,self.code)
        self.bar.add(self.lang)
        self.keys=self.button('显示或隐藏点墨键盘  F8',self.k.toggle,self.picture('keyboard'))
        self.bar.add(self.keys)
        self.link=self.picture('offline')
        self.net=self.button('网络与代理',lambda:self.dispatch('panel','net'),self.link)
        self.bar.add(self.net)
        self.speaker=self.picture('audio')
        self.audio=self.button('系统声音',lambda:self.dispatch('panel','sound'),self.speaker)
        self.bar.add(self.audio)
        self.output=QuickLevel(self,False)
        self.backlight=QuickLevel(self,True)
        self.charge=Gtk.Label()
        self.cell=Gtk.Image()
        self.power=style(self.button('电池电量',self.show_panel,self.cell,self.charge),'meter')
        self.power.get_child().set_spacing(4)
        self.reading=None
        self.bar.add(self.power)
        self.menu=self.button('控制中心',self.show_panel,self.picture('tune'))
        self.bar.add(self.menu)
        self.clock=Gtk.Label()
        digits=Pango.AttrList()
        digits.insert(Pango.attr_font_features_new("tnum=1,kern=0"))
        self.clock.set_attributes(digits)
        self.charge.set_attributes(digits)
        self.time=self.button('日期和控制中心',self.show_panel,self.clock)
        self.bar.add(self.time)
        self.pop=style(Gtk.Popover.new(self.menu),'quick')
        self.pop.set_position(Gtk.PositionType.BOTTOM)
        self.pop.set_modal(True)
        self.content=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=10)
        self.popscroll=Gtk.ScrolledWindow()
        self.popscroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
        self.popscroll.set_propagate_natural_height(True)
        self.popscroll.add(self.content)
        self.pop.add(self.popscroll)
        self.pop.connect('closed',self.closed)
        self.pop.connect('notify::visible',self.panel_tooltips)
        self.width=desk.win.get_default_size().width
        self.bar.show_all()
        self.k.panel.set_no_show_all(True)
        self.k.on_state=self.input_state
        self.bar.connect('size-allocate',self.resize)
        desk.win.connect('size-allocate',self.screen_size)
        self.bar.connect('notify::scale-factor',lambda *_:self.redraw())
        desk.stack.connect('notify::visible-child-name',lambda *_:self.location())
        self.redraw()
        self.tick()
        self.timer=GLib.timeout_add_seconds(3,self.tick)
        self.output.refresh()
        self.bar.connect('destroy',self.dispose)

    def dispose(self,*args):
        self.disposed=True
        GLib.source_remove(self.timer)
        Gtk.StyleContext.remove_provider_for_screen(self.desk.win.get_screen(),self.css)

    def button(self,title,action,*items):
        b=Gtk.Button()
        b.set_tooltip_text(title)
        b.get_accessible().set_name(title)
        b.set_focus_on_click(False)
        row=Gtk.Box(spacing=7)
        for item in items:
            row.add(Gtk.Label(label=item) if isinstance(item,str) else item)
        b.add(row)
        b.connect('clicked',lambda _:action())
        return b

    def picture(self,name):
        w=Gtk.Image()
        self.paint(w,name)
        return w

    def paint(self,w,name):
        self.pictures[w]=name
        # GTK's vector loader also works on Alpine without a system icon theme.
        w.set_from_pixbuf(icon(name,self.dark,1))

    def dispatch(self,name,value):
        if self.dialog:return
        self.pop.popdown()
        if name in ('panel','session','mode'):
            self.desk.android.hide(remember=name=='panel' and value=='agent')
            if self.desk.browser_state()=='single':self.desk.hide_browser()
            if self.desk.stack.get_visible_child_name()=='native':self.desk.stage.back()
        self.desk.send('action',dict(op='bar',name=name,value=value))

    def closed(self,*_):
        if self.desk.stack.get_visible_child_name()=='native':self.desk.stage.show()

    def continue_app(self):
        item=self.desk.android.candidate()
        if item:self.desk.send('action',dict(op='androidContinue',**item))

    def location(self):
        here=self.context
        if self.desk.stack.get_visible_child_name()=='native':here='本机应用'
        elif self.desk.stack.get_visible_child_name()=='android':here='Android'
        elif self.desk.browser and self.desk.sheet.get_visible():here='浏览器'
        visible(self.web,self.desk.browser_state()=='hidden')
        self.place.set_text('试用  ·  '+here if Path('/run/agentos/trial').exists() else here)
        manager=getattr(self.desk,'android',None)
        item=manager.candidate() if manager and self.desk.browser_state()!='single' else None
        visible(self.resume,item)
        if item:
            from navigation import picture
            key,_,clone=item['key'].partition('@')
            label={'personal':'个人便笺','work':'工作便笺','reader':'轻阅'}[key]+('分身' if clone else '')
            full='继续'+label
            self.resume.set_tooltip_text(full)
            self.resume.get_accessible().set_name(full)
            self.resume_icon.set_from_pixbuf(picture('book' if key=='reader' else 'note',self.dark))

        self.fit()

    def model_status(self,data,host=False):
        info=model_info(data,host)
        if self.model==info:return
        self.model=info
        if info:
            short,title,details,tone=info
            ctx=self.engine.get_style_context()
            for cls in ('idle','pending','failed','ready'):
                (ctx.add_class if cls==tone else ctx.remove_class)(cls)
            self.engine_label.set_text(short)
            hint=title+' · '+details+'，管理加速和休眠'
            self.engine.set_tooltip_text(hint)
            self.engine.get_accessible().set_name(hint)
        self.fit()
        if self.pop.get_visible():self.show_model_info()

    def show_model_info(self):
        if self.model:
            short,title,details,_=self.model
            self.model_title.set_text(title)
            self.model_detail.set_text(details)
            self.model_button.get_accessible().set_name(title+' · '+details+'，管理加速和休眠')
        visible(self.model_button,self.model)

    def fit(self):
        # Measure the active locale, names, font and battery string. Preserve
        # the instance name and control center even on a very crowded phone.
        if not hasattr(self,'width'):return
        caption=self.resume.get_accessible().get_name() if self.resume.get_visible() else ''
        state=(self.width,self.menu.get_preferred_width()[1],self.recording,self.dark,self.bar.get_scale_factor(),self.code.get_text(),
               self.web.get_visible(),self.charge.get_text(),self.clock.get_text(),self.place.get_text(),caption,self.model)
        if getattr(self,'last_layout',None)==state:return
        self.last_layout=state
        if caption:
            self.resume_text.set_text(caption)
            visible(self.resume_icon,True)
        visible(self.web_label,self.web.get_visible())
        visible(self.home,True)
        visible(self.mic,self.recording)
        visible(self.engine,self.width>=580 and self.model)
        visible(self.place,self.width>=700)
        visible(self.net,True)
        visible(self.audio,self.width>=480)
        visible(self.lang,True)
        visible(self.power,self.charge.get_text())
        visible(self.time,True)
        def crowded():
            return sum(w.get_preferred_width()[1] for w in self.bar.get_children()
                       if w.get_visible())+24>self.width
        for widget in (self.place,self.engine,self.web_label,self.audio,self.net):
            if not crowded():return
            visible(widget,False)
        if self.resume.get_visible():
            if crowded():visible(self.resume_icon,False)
            if crowded():self.resume_text.set_text(self.resume.get_accessible().get_name().removeprefix('继续'))
        if crowded():visible(self.time,False)
        if crowded() and caption:
            visible(self.home,False)
            if crowded():self.resume_text.set_text(caption.removeprefix('继续').replace('便笺分身','分身'))
        if crowded():visible(self.lang,False)
        if crowded():visible(self.home,False)

    def input_state(self):
        k=self.k
        k.panel.set_visible(bool(k.opened or k.menu or k.ctrl.preedit or k.ctrl.accent))
        code='us' if k.secure else k.ctrl.code
        self.code.set_text({'us':'EN','zh':'中','jp':'日','kr':'한','ara':'ع'}.get(code,code.upper()))
        self.fit()
        self.lang.set_sensitive(not k.secure)
        self.lang.set_tooltip_text(dianmo.LAYOUTS[code]['title']+'  ·  Ctrl + Space')

    def screen_size(self,w,alloc):
        if self.pop.get_visible():
            self.popscroll.set_max_content_height(max(150,alloc.height-115))

    def resize(self,w,alloc):
        if self.width!=alloc.width:
            self.width=alloc.width
            if self.pop.get_visible():self.panel_size()
            GLib.idle_add(self.redraw)
        elif getattr(self,'last_layout',None) and self.last_layout[1]!=self.menu.get_preferred_width()[1]:
            # Padding changes take effect on the next GTK allocation.
            GLib.idle_add(self.fit)

    def redraw(self):
        for w in (self.bar,self.pop,self.k.panel):
            ctx=w.get_style_context()
            (ctx.add_class if self.dark else ctx.remove_class)('night')
        for img,name in self.pictures.items():self.paint(img,name)
        small=self.width<580
        ctx=self.bar.get_style_context()
        (ctx.add_class if small and self.reading else ctx.remove_class)('compact')
        path=('mark-small' if small else 'horizontal')+('-dark' if self.dark else '')+'.svg'
        self.brand.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(str(HERE/path),24 if small else 108,24))
        self.input_state()
        self.location()
        self.tick()

    def refresh_network(self):
        self.network=network_link()
        report=network.check_state()
        route={'direct':'直连','http':'HTTP 代理','socks5':'SOCKS5 代理','claw':'ClawVPN','invalid':'代理设置异常'}[report['route']]
        state=report['status']
        link={'wifi':'Wi-Fi','wired':'有线网络','offline':'未连接网络'}[self.network]
        self.netname={'unknown':link,'expired':'检测已过期','checking':'正在检测','verified':'检测通过',
                      'invalid':'检查代理'}.get(state,'未能验证')
        self.netglyph=('reachable' if state=='verified' else self.network if state in
                       ('unknown','checking','expired') else 'unverified')
        details={'unknown':'未检测互联网','verified':'检测站点可达','checking':'正在检测',
                 'expired':'检测已过期','invalid':'请检查代理'}.get(state,'未能验证检测站点')
        self.nethint=' · '.join((link,route,details))
        self.paint(self.link,self.netglyph)
        self.net.set_tooltip_text(self.nethint)
        self.net.get_accessible().set_name(self.nethint+'，网络与代理')
        if self.pop.get_visible():
            self.network_label.set_text(self.netname)
            self.paint(self.network_icon,self.netglyph)
            self.netbutton.set_tooltip_text(self.nethint)
            self.netbutton.get_accessible().set_name(self.nethint+'，网络与代理')
        return False

    def tick(self):
        if hasattr(self.desk,'refresh_compute'):self.desk.refresh_compute(self)
        t=time.localtime()
        self.date=f'{t.tm_mon}月{t.tm_mday}日  周{"一二三四五六日"[t.tm_wday]}'
        self.clock.set_text((self.date+'    ' if self.width>=830 else '')+time.strftime('%H:%M',t))
        self.refresh_network()
        reading=battery.read()
        if reading!=self.reading or self.dark!=getattr(self,'cell_dark',None):
            self.reading=reading
            self.cell_dark=self.dark
            ctx=self.bar.get_style_context()
            (ctx.add_class if self.width<580 and reading else ctx.remove_class)('compact')
            self.charge.set_text(reading.label if reading else '')
            if reading:
                self.cell.set_from_pixbuf(battery.glyph(reading,self.dark))
                self.power.get_accessible().set_name(reading.description+'，打开控制中心')
                self.power.set_tooltip_text(reading.description)
                self.power.set_has_tooltip(not self.pop.get_visible())
            else:self.cell.clear()
            if self.pop.get_visible():self.update_power_detail()
        self.fit()
        if self.pop.get_visible():
            self.output.refresh()
            self.backlight.refresh()
            self.detail.set_text(resources())
            self.today.set_text(self.date)
        return True

    def system_audio(self,item):
        if item:
            volume=item['percent']
            quiet=item['muted'] or volume==0
            self.paint(self.speaker,'mute' if quiet else 'quiet' if volume<50 else 'audio')
            title='系统声音 · '+('已静音' if item['muted'] else str(volume)+'%')
        else:
            self.paint(self.speaker,'audio')
            title='声音设置 · 未检测到默认输出'
        self.audio.set_tooltip_text(title)
        self.audio.get_accessible().set_name(title)
        self.audio.set_has_tooltip(not self.pop.get_visible())

    def modal_changed(self,opened):
        if opened==self.dialog:return
        self.dialog=opened
        if opened and self.pop.get_visible():self.pop.popdown()
        # Leave the input method available for dialogs with editable fields.
        for widget in (self.home,self.engine,self.web,self.resume,self.mic,self.net,
                       self.audio,self.power,self.menu,self.time):
            widget.set_sensitive(not opened)
        if opened and self.desk.ui.get_mapped():self.desk.ui.grab_focus()

    def update(self,d):
        self.modal_changed(bool(d.get('dialog')))
        self.living=bool(d.get('living'))
        self.context=d.get('context','')[:10] or '智能桌面'
        self.recording=bool(d.get('recording'))
        self.location()
        dark=bool(d.get('dark'))
        if self.dark!=dark:
            self.dark=dark
            if getattr(self.desk,'android',None) and self.desk.android.view:self.desk.android.view.tools.theme(dark)
            for _,sheet in getattr(self.desk,'views',{}).values():sheet.tools.theme(dark)
            self.redraw()
        self.level=max(0,min(100,int(d.get('volume',80))))
        if self.level:self.restore=self.level
        if self.pop.get_visible():
            self.audio.set_has_tooltip(False)
            self.percent.set_text(str(self.level)+'%')
            self.scale.handler_block(self.changed)
            self.scale.set_value(self.level)
            self.scale.handler_unblock(self.changed)
            self.paint(self.silence,'music' if self.level else 'mute')

    def update_power_detail(self):
        if self.reading:
            self.panel_cell.set_from_pixbuf(battery.glyph(self.reading,self.dark))
            self.panel_charge.set_text(self.reading.description)
        visible(self.power_detail,self.reading)

    def panel_tooltips(self,*_):
        for control in (self.menu,self.time,self.power,self.audio):
            control.set_has_tooltip(not self.pop.get_visible())

    def panel_size(self):
        self.content.set_size_request(min(310,self.width-60),-1)
        self.popscroll.set_max_content_height(max(150,self.desk.win.get_allocated_height()-115))

    def show_panel(self):
        if self.dialog:return
        if self.pop.get_visible():
            self.pop.popdown()
            return
        if self.desk.stack.get_visible_child_name()=='native':self.desk.stage.release_keys()
        self.generation+=1
        for row in (self.output,self.backlight):
            if row.box.get_parent():self.content.remove(row.box)
            visible(row.box,False)
        for w in list(self.pictures):
            if not w.is_ancestor(self.bar) and w not in (self.output.icon,self.backlight.icon):del self.pictures[w]
        q=self.content
        for w in q.get_children():w.destroy()
        def pair(*items):
            row=Gtk.Box(spacing=9,homogeneous=True)
            for w in items:row.add(w)
            q.add(row)
        def send(n,v):return lambda:self.dispatch(n,v)
        def action(name,title,n,v):return self.button(title,send(n,v),self.picture(name),title)
        title=Gtk.Box(spacing=12)
        self.today=style(Gtk.Label(label=self.date),'secondary')
        title.add(style(Gtk.Label(label='控制中心'),'title'))
        title.pack_end(self.today,False,False,0)
        title.set_margin_bottom(4)
        q.add(title)
        self.power_detail=Gtk.Box(spacing=8)
        self.panel_cell,self.panel_charge=Gtk.Image(),Gtk.Label()
        self.power_detail.add(self.panel_cell)
        self.power_detail.add(self.panel_charge)
        self.power_detail.show_all()
        q.add(self.power_detail)
        self.update_power_detail()
        self.refresh_network()
        self.network_label=Gtk.Label(label=self.netname)
        self.network_icon=self.picture(self.netglyph)
        self.netbutton=self.button('网络与代理',send('panel','net'),self.network_icon,self.network_label)
        self.netbutton.set_tooltip_text(self.nethint)
        self.netbutton.get_accessible().set_name(self.nethint+'，网络与代理')
        pair(self.netbutton,action('mic','语音与朗读','panel','voice'))
        self.theme=action('sun','浅色模式','theme','light') if self.dark else action('moon','深色模式','theme','dark')
        self.mode=action('chat','对话模式','mode','chat') if self.living else action('window','窗口模式','mode','window')
        pair(self.theme,self.mode)
        pair(action('window','显示设置','panel','display'),action('bluetooth','蓝牙','panel','bluetooth'))
        row=style(Gtk.Box(spacing=5),'vol')
        self.warning=style(Gtk.Label(),'secondary')
        visible(self.warning,False)
        q.add(self.warning)
        q.add(self.backlight.box)
        q.add(self.output.box)
        self.silence=self.picture('music' if self.level else 'mute')
        toggle=lambda:self.desk.send('action',dict(op='bar',name='volume',value=0 if self.level else self.restore))
        self.mute=self.button('媒体静音或恢复音量',toggle,self.silence)
        row.add(self.mute)
        row.add(Gtk.Label(label='媒体'))
        self.scale=Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,0,100,1)
        self.scale.set_draw_value(False)
        self.scale.get_accessible().set_name('媒体音量')
        self.scale.set_value(self.level)
        self.changed=self.scale.connect('value-changed',lambda slider:self.desk.send('action',dict(op='bar',name='volume',value=round(slider.get_value()))))
        row.pack_start(self.scale,True,True,0)
        self.percent=Gtk.Label(label=str(self.level)+'%')
        self.percent.set_width_chars(5)
        row.add(self.percent)
        q.add(row)
        q.add(action('audio','声音输入与输出','panel','sound'))
        labels=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=2)
        self.model_title=style(Gtk.Label(xalign=0),'model-name')
        self.model_detail=style(Gtk.Label(xalign=0),'secondary')
        self.model_detail.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self.model_detail.set_max_width_chars(27)
        labels.add(self.model_title)
        labels.add(self.model_detail)
        self.model_button=style(self.button('对话服务',send('panel','compute'),self.picture('processor'),labels),'compute')
        labels.set_hexpand(True)
        self.model_button.get_child().add(Gtk.Label(label='›'))
        q.add(self.model_button)
        self.model_button.show_all()
        self.show_model_info()
        self.detail=style(Gtk.Label(label=resources()),'secondary')
        self.detail.set_margin_top(2)
        q.add(self.detail)
        if Path('/run/agentos/trial').exists():
            q.add(style(Gtk.Label(label='正在试用，关机后清除所有文件'),'secondary'))
            q.add(action('tune','系统设置','panel','home'))
        else:pair(action('tune','系统设置','panel','home'),action('switch','切换用户','session','switch'))
        self.shutdown=action('power','关闭系统','session','shutdown')
        q.add(self.shutdown)
        self.panel_size()
        self.popscroll.get_vadjustment().set_value(0)
        self.pop.show_all()
        self.pop.popup()
        self.output.refresh()
        self.backlight.refresh()
