"""Desktop side of the opt-in, offline, shared-kernel Android preview."""
import array
import time
from types import SimpleNamespace
from android_stream import Stream,receive_buffer
import json
import os
from pathlib import Path
import re
import socket
import struct

PACKAGE='io.agentos.preview.notes.personal'
KEY='personal'
KIND='shared-kernel-v1'
LIMIT=16384

def first_picture(reader,authorize):
    # An activity can own focus before it submits any pixels. Re-read only
    # the verified stream, never the intent or the input that opened it.
    deadline=time.monotonic()+20
    while time.monotonic()<deadline:
        authorize()
        pic=reader.next()
        authorize()
        pixels=pic.get_pixels()
        if len(pixels)>4 and pixels.count(pixels[:4])*4!=len(pixels):return pic
        time.sleep(.35)
    raise ValueError('应用尚未显示内容，请稍后重试')

class Reader(Stream):
    """The service launches the helper. Only this desktop receives its channels."""
    frame_timeout=32
    def __init__(self,s):
        self.reset_stream()
        self.process=None
        fds=array.array('i')
        try:
            data,anc,flags,_=s.recvmsg(64,socket.CMSG_SPACE(2*fds.itemsize),socket.MSG_CMSG_CLOEXEC)
            for level,kind,payload in anc:
                if level==socket.SOL_SOCKET and kind==socket.SCM_RIGHTS:
                    fds.frombytes(payload[:len(payload)-len(payload)%fds.itemsize])
            if len(fds)!=2 or flags & socket.MSG_CTRUNC:
                raise PermissionError('显示连接未获授权，请重新打开应用')
            while len(data)<64:
                part=s.recv(64-len(data))
                if not part:raise ConnectionError('显示通道已关闭')
                data+=part
            self.controls=socket.socket(fileno=fds.pop())
            self.controls.settimeout(8)
            with socket.socket(fileno=fds.pop()) as channel:
                self.process=SimpleNamespace(stdin=channel.makefile('wb',0),stdout=channel.makefile('rb',0))
            self.shared=receive_buffer(self.controls,data[:32],data[32:])
            if self.read(4,time.monotonic()+10)!=struct.pack('>i',1):
                raise PermissionError('显示进程未就绪')
        except BaseException:
            self.close()
            raise
        finally:
            for fd in fds:os.close(fd)

    def close(self):
        if self.process:
            self.process.stdin.close()
            self.process.stdout.close()
            self.process=None
        if self.controls:self.controls.close()
        if self.shared:self.shared.close()
        self.controls=self.shared=self.cached=None

class Local:
    documents=stream=None
    targets={KEY:0}

    def __init__(self,config):
        if (set(config)!={'kind','session','uid','sha256'} or config['kind']!=KIND or
                type(config['uid']) is not int or config['uid']!=os.getuid() or
                any(not isinstance(config[k],str) or not re.fullmatch(r'[0-9a-f]{64}',config[k])
                    for k in ('session','sha256'))):
            raise ValueError('本机 Android 配置无效')
        self.config=config.copy()
        self.private=None
        self.cold=True
        self.path=Path('/run/agentos/android')/(str(os.getuid())+'.local')
        if not self.path.is_socket() or self.path.is_symlink():raise ValueError('本机 Android 服务不可用')

    def attach(self):
        # Only the desktop claims this single-use channel at login. The public
        # config lets the CLI check availability, never read the bearer secret.
        self.private=self.call('attach')
        if not isinstance(self.private,str) or not re.fullmatch('[a-f0-9]{64}',self.private):
            raise ValueError('无法连接本机 Android 服务')

    def guard(self):
        from android_control import settings
        if settings()!=self.config:raise ValueError('本机 Android 会话已结束')

    def call(self,action,**options):
        self.guard()
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(650 if action in ('install','prepare','remove','stop') else 145)
            s.connect(str(self.path))
            if struct.unpack('3i',s.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1]!=0:
                raise PermissionError('Android 服务身份不符')
            s.sendall(json.dumps(dict(session=self.private or self.config['session'],action=action,**options),
                                 ensure_ascii=False).encode()+b'\n')
            if action=='stream':
                reader=Reader(s)
                try:self.guard()
                except BaseException:
                    reader.close()
                    raise
                return reader
            with s.makefile('rb') as f:
                result=f.read(LIMIT+1)
        self.guard()
        if not result or len(result)>LIMIT:raise ValueError('Android 未返回完整结果')
        msg=json.loads(result)
        if 'error' in msg:raise ValueError(msg['error'])
        return msg['value']

    def inspect(self,key):
        if key!=KEY:raise ValueError('应用未授权')
        item=self.call('inspect')
        self.cold=item.get('cold',False)
        return item

    def listing(self):
        item=self.inspect(KEY)
        return dict(available=True,items=[item],multi=False,localPreview=True,persistent=item.get('persistent',False))

    def execute(self,req):
        action=req['action']
        if req['key']!=KEY or action not in ('install','stop','remove','open','append'):
            raise ValueError('此应用不支持该操作')
        item=self.call('prepare' if action in ('open','append') else action,revision=req['revision'])
        self.cold=False
        return item

    def stop(self,key):
        current=self.inspect(key)
        if current['running']:self.call('stop',revision=current['revision'])

    def make_app(self):
        from android_view import App,LaunchError
        runtime=self
        class LocalApp(App):
            def __init__(self):
                super().__init__('local',PACKAGE,runtime.guard,stream=True)
                self.window=None

            def _focused(self):
                self.authorize()
                token=runtime.call('focus')
                if not token or token!=self.window:raise PermissionError('应用窗口已变化，请重新打开')
                return token

            def launch(self,text=''):
                self.authorize()
                try:self.window=runtime.call('launch',text=text)
                except ValueError as exc:
                    if text:raise LaunchError('重新打开后，请先核对草稿。系统不会重复添加文字。') from exc
                    raise LaunchError(str(exc)) from exc
                return self.window

            def _capture(self):
                self.authorize()
                if self.reader is None:
                    self.reader=runtime.call('stream',window=self.window)
                    pic=first_picture(self.reader,self.authorize)
                else:pic=self.reader.next()
                self.authorize()
                if (pic.get_width(),pic.get_height())!=(480,800):
                    raise PermissionError('显示区域已变化')
                self.size=(480,800)
                return pic

            def input(self,action,*points):
                self.authorize()
                if not self.size:raise ValueError('请先刷新应用画面')
                if action!='back' or points:raise ValueError('不支持此操作')
                if not runtime.call('back',window=self.window):
                    from android_view import BackExit
                    raise BackExit()
        return LocalApp()
