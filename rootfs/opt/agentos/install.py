"""Graphical installer for new disks. Never partition the build or host filesystem."""
import os,sys,re,stat,threading
from pathlib import Path
from install_storage import IMAGE, MAX_DISK, ROOT_START, EFI_BYTES, layout, write_disk, disk_id
from welcome import Window,button,label,box,Gtk,GLib
def disks():
    source=Path('/installer-device').read_text().strip()
    result={}
    for entry in sorted(Path('/sys/block').iterdir()):
        if not re.fullmatch(r'(?:vd[a-z]|sd[a-z]|nvme\d+n\d+)',entry.name):continue
        path='/dev/'+entry.name
        try:
            size=int((entry/'size').read_text())*512
            if source.startswith(path) or not IMAGE.stat().st_size<=size<=MAX_DISK or (entry/'ro').read_text().strip()!='0':continue
            if int((entry/'queue/logical_block_size').read_text())!=512:continue
            if any(entry.glob('*/partition')) or any((entry/'holders').iterdir()):continue
            if int((entry/'removable').read_text())!=0:continue
            with open(path,'rb') as d:
                if d.read(65536)!=bytes(65536):continue
                d.seek(size-65536)
                if d.read(65536)!=bytes(65536):continue
            result[path]=(size,disk_id(entry))
        except OSError:continue
    return result

def transfer(path,identity,expand,notify):
    if disks().get(path)!=identity:raise ValueError('磁盘状态发生变化，请重新检测')
    target=os.open(path,os.O_RDWR|os.O_EXCL|os.O_NOFOLLOW)
    try:
        if not stat.S_ISBLK(os.fstat(target).st_mode):raise ValueError('需要块设备')
        write_disk(target,identity,expand,notify)
    finally:os.close(target)

class Setup(Window):
    def __init__(self):
        self.rc=42;self.busy=False
        super().__init__('安装助手',self.stop)
        self.pick()
    def stop(self):
        if not self.busy:Gtk.main_quit()
    def pick(self):
        self.targets=disks()
        if self.targets:self.header('安装 AgentOS','第 1 步   选择一块空白磁盘')
        else:self.header('体验 AgentOS','无需安装，直接进入对话桌面。')
        self.list=Gtk.ComboBoxText()
        for path,(size,_) in self.targets.items():
            self.list.append(path,f'{path}     ·     {size/(1024**3):.1f} GiB')
        if self.targets:
            self.list.set_active(0);self.card.add(self.list)
            self.expand=Gtk.CheckButton(label='使用整块空白磁盘')
            self.expand.set_active(True)
            self.card.add(self.expand)
            self.summary=label('')
            self.card.add(self.summary)
            self.expand.connect('toggled',self.describe)
            self.list.connect('changed',self.describe)
            self.describe()
            self.next=button('继续',self.confirm)
            self.card.add(self.next)
        trial=button('先试用桌面' if self.targets else '开始试用',self.try_desktop,'link' if self.targets else 'action')
        self.card.add(trial)
        self.card.add(label('试用文件仅保存在内存中，关机后清除。'))
        if not self.targets:self.card.add(label('安装需要 7 GiB 至 2 TiB 的空白磁盘。'))
        self.card.add(button('重新检测磁盘',self.pick,'link'))
        self.show()
        (self.next if self.targets else trial).grab_focus()
        print('AgentOS | installer ready',list(self.targets),flush=True)
    def try_desktop(self):
        if not self.busy:
            self.rc=44
            self.stop()
    def describe(self,*_):
        path=self.list.get_active_id()
        if not path:return
        size=self.targets[path][0]
        root=layout(size,self.expand.get_active())-ROOT_START
        extra=size-root-ROOT_START-EFI_BYTES
        text=f'系统、应用与个人文件共用 {root/2**30:.1f} GiB'
        if extra>=1024**2:text+=f'，另留 {extra/2**30:.1f} GiB 未分配'
        self.summary.set_text(text+'。')
    def confirm(self):
        self.target=self.list.get_active_id()
        self.grow=self.expand.get_active()
        summary=self.summary.get_text()
        self.header('确认安装','第 2 步   核对目标磁盘')
        self.card.add(label(self.target+'   ·   '+str(round(self.targets[self.target][0]/2**30,1))+' GiB','head'))
        self.card.add(label(summary))
        self.card.add(label('将写入启动记录和分区表。检测到已有数据会停止安装。','alert'))
        self.agree=Gtk.CheckButton(label='我已确认使用这块空白磁盘')
        self.card.add(self.agree)
        go=button('开始安装',self.begin);go.set_sensitive(False)
        self.agree.connect('toggled',lambda w:go.set_sensitive(w.get_active()))
        self.card.add(go)
        self.card.add(button('返回',self.pick,'link'))
        self.show();self.agree.grab_focus()
    def begin(self):
        if not self.agree.get_active() or self.busy:return
        self.busy=True
        self.header('正在安装','第 3 步   请保持设备通电')
        self.progress=Gtk.ProgressBar()
        self.note=label('准备中')
        self.card.add(self.progress);self.card.add(self.note)
        self.show()
        def worker():
            try:transfer(self.target,self.targets[self.target],self.grow,lambda *a:GLib.idle_add(self.update,*a))
            except Exception as e:GLib.idle_add(self.done,str(e))
            else:GLib.idle_add(self.done,'')
        threading.Thread(target=worker).start()
    def update(self,text,n):
        self.note.set_text(f'{text}   {n:.0%}')
        self.progress.set_fraction(n)
    def done(self,error):
        self.busy=False
        if error:
            self.header('未完成安装',error)
            self.card.add(button('返回磁盘选择',self.pick))
        else:
            self.header('安装完成','移除安装介质，再从新磁盘启动并创建账户。')
            self.card.add(button('重新启动',self.restart))
            self.card.add(button('关机',self.stop,'link'))
        self.show()
        print('AgentOS | install result',error or 'OK',flush=True)
    def restart(self):
        self.rc=43;self.stop()
if __name__=='__main__':
    gui=Setup();Gtk.main();sys.exit(gui.rc)
