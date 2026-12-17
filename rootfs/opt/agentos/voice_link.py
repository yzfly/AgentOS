"""Private, opt-in virtio channel between the personal desktop and its host."""
import base64, io, json, os, secrets, select, time, wave
from pathlib import Path

PORT=Path('/dev/virtio-ports/org.agentos.speech')
CONFIG=Path('/run/agentos/speech')
KEYS={'whisper','qwen','tts'}
MAX_REPLY=10*1024*1024
MAX_REQUEST=1100000

def enabled():
    if os.getuid()!=1000 or not os.access(PORT,os.R_OK|os.W_OK):return set()
    try:return KEYS.intersection(CONFIG.read_text().strip().split(':'))
    except (OSError,UnicodeError):return set()

def validate(data,rate,seconds):
    if len(data)>rate*2*seconds+256:raise ValueError('音频过长')
    with wave.open(io.BytesIO(data),'rb') as f:
        count=f.getnframes()
        if (f.getsampwidth(),f.getnchannels(),f.getframerate(),f.getcomptype())!=(2,1,rate,'NONE'):
            raise ValueError('不支持的音频格式')
        if not 1<=count<=rate*seconds or len(f.readframes(count))!=count*2:
            raise ValueError('音频不完整')
    return data

def send(fd,obj,deadline):
    data=memoryview(b'\n'+json.dumps(obj,separators=(',',':')).encode()+b'\n')
    while data:
        if time.monotonic()>deadline:raise TimeoutError
        if not select.select([],[fd],[],.2)[1]:continue
        try:n=os.write(fd,data[:8192])
        except BlockingIOError:continue
        if not n:raise EOFError
        data=data[n:]

def exchange(fd,key,payload,cancelled,receive=None):
    ident=secrets.token_hex(16)
    deadline=time.monotonic()+630
    packet=dict(id=ident,key=key,**payload)
    count=0
    complete=False
    try:
        send(fd,packet,time.monotonic()+12)
        buf=bytearray()
        while time.monotonic()<deadline:
            if cancelled():return None
            if not select.select([fd],[],[],.12)[0]:continue
            try:part=os.read(fd,65536)
            except BlockingIOError:continue
            if not part:raise EOFError
            buf.extend(part)
            if len(buf)>MAX_REPLY:raise ValueError('语音响应过长')
            if b'\n' not in part:continue
            while b'\n' in buf:
                end=buf.index(10)
                line=buf[:end]
                del buf[:end+1]
                if not line:continue
                try:reply=json.loads(line)
                except (ValueError,UnicodeError):continue
                if not isinstance(reply,dict) or reply.get('id')!=ident:continue
                if 'error' in reply:
                    complete=True
                    raise ValueError(reply['error'])
                if 'pcm' in reply:
                    encoded=reply['pcm']
                    if (not receive or key!='tts' or type(reply.get('offset'))!=int or reply['offset']!=count or
                        not isinstance(encoded,str) or len(encoded)>174764):
                        raise ValueError('朗读数据顺序错误')
                    pcm=base64.b64decode(encoded,validate=True)
                    count+=len(pcm)//2
                    if not pcm or len(pcm)%2 or len(pcm)>131072 or count>24000*150:
                        raise ValueError('朗读音频长度异常')
                    receive(pcm)
                    continue
                if count or 'frames' in reply:
                    if not count or reply.get('frames')!=count or 'audio' in reply:
                        raise ValueError('朗读音频不完整')
                complete=True
                return reply
        raise TimeoutError
    finally:
        if not complete:
            try:send(fd,dict(id=ident,key='cancel'),time.monotonic()+.5)
            except (OSError,EOFError):pass

def request(key,payload,cancelled,receive=None):
    if key not in enabled():raise ValueError('未连接个人电脑的语音服务')
    try:
        fd=os.open(PORT,os.O_RDWR|os.O_NONBLOCK|os.O_NOCTTY)
        try:return exchange(fd,key,payload,cancelled,receive)
        finally:os.close(fd)
    except (OSError,EOFError) as exc:
        if cancelled():return None
        raise ValueError('个人电脑语音服务未响应，请检查连接后重试') from exc

def listen(key,path,cancelled,report=None):
    audio=validate(path.read_bytes(),16000,25)
    reply=request(key,dict(audio=base64.b64encode(audio).decode()),cancelled)
    if reply is None:return ''
    if report is not None:
        data=reply.get('evidence') or {}
        gpu=(key=='whisper' and data.get('backend') in ('cuda','vulkan')
             and isinstance(data.get('device'),str) and data['device'].isprintable()
             and 0<len(data['device'])<=140 and type(data.get('matmuls')) is int and data['matmuls']>0)
        report(dict(backend=data['backend'] if gpu else 'cpu',device=data['device'] if gpu else 'CPU',
                    variant=('Small' if gpu else 'Tiny') if key=='whisper' else '0.6B'))
    return reply['text'].strip()

def speak(text,path,cancelled,receive=None):
    if receive is None:reply=request('tts',dict(text=text),cancelled)
    else:reply=request('tts',dict(text=text,stream=True),cancelled,receive)
    if reply is None:return None
    if 'frames' in reply:return reply['evidence']
    data=validate(base64.b64decode(reply['audio'],validate=True),24000,150)
    path.write_bytes(data)
    return reply['evidence']
