"""Local inference for one private virtio serial channel. No TCP service or shared files."""
import base64,hashlib,json,os,re,socket,subprocess as sp,tempfile,threading,time,wave
from pathlib import Path
import accelerator,catalog,network,voice_link,recognition

ROOT=Path(__file__).resolve().parent

def prepare(selection,model_dir,download=False):
    keys=tuple(selection.split(':')) if selection else ()
    if not keys:return keys
    if not set(keys)<=voice_link.KEYS:raise ValueError('不支持的语音模型')
    checks=(ROOT/'speech.sha256').read_text().splitlines()
    for key in keys:
        if not (model_dir/key/'.ready').is_file():
            if not download:raise ValueError('请先使用 prepare --speech 准备语音模型')
            print('下载并校验语音模型',key,flush=True)
            if not catalog.guard.acquire(False):raise ValueError('请等待当前下载完成')
            catalog.install(key)
            if not (model_dir/key/'.ready').is_file():raise ValueError(catalog.status.get(key,'模型未就绪'))
        count=0
        for row in checks:
            expected,rel=row.split('  ',1)
            if not rel.startswith(key+'/'):continue
            h=hashlib.sha256()
            with (model_dir/rel).open('rb') as stream:
                while block:=stream.read(1048576):h.update(block)
            if h.hexdigest()!=expected:raise ValueError('语音模型校验失败 '+rel)
            count+=1
        if count!={'whisper':3,'qwen':6,'tts':2}[key]:raise ValueError('语音模型清单不完整')
    print('已验证语音模型','、'.join(keys),flush=True)
    return keys

class Bridge:
    def __init__(self,keys,backend,models):
        import services
        self.services=services
        self.models=models
        services.STORE=models
        self.backend=backend
        self.keys=keys
        self.small=recognition.provision(models,backend) if 'whisper' in keys else None
        self.sock,self.child=socket.socketpair()
        self.guard=threading.Lock()
        self.writing=threading.Lock()
        self.done=threading.Event()
        self.current=None
        self.job=None
        self.thread=threading.Thread(target=self.loop,daemon=True)
        self.thread.start()

    def launch(self,args,env):
        fd=self.child.fileno()
        env=dict(env,AGENTOS_SPEECH_FD=str(fd),AGENTOS_SPEECH_KEYS=':'.join(self.keys))
        try:return sp.Popen(args,env=env,pass_fds=(fd,))
        finally:self.child.close()

    def transmit(self,ident,**fields):
        data=json.dumps(dict(id=ident,**fields),separators=(',',':')).encode()+b'\n'
        if len(data)>=voice_link.MAX_REPLY:raise ValueError('响应过长')
        with self.writing:self.sock.sendall(data)

    def cancel(self,ident=None):
        with self.guard:
            if self.current and (ident is None or ident==self.current[0]):
                self.current[1].silence()

    def close(self):
        self.done.set()
        self.child.close()
        try:self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:pass
        self.cancel()
        self.thread.join(timeout=4)
        if self.job:self.job.join(timeout=10)
        self.sock.close()

    def loop(self):
        try:
            with self.sock.makefile('rb') as stream:
                while not self.done.is_set():
                    raw=stream.readline(voice_link.MAX_REQUEST+1)
                    if not raw or len(raw)>voice_link.MAX_REQUEST:break
                    if raw==b'\n':continue
                    try:msg=json.loads(raw)
                    except (ValueError,RecursionError):continue
                    if not isinstance(msg,dict):continue
                    ident=msg.get('id')
                    if not isinstance(ident,str) or not re.fullmatch('[0-9a-f]{32}',ident):continue
                    key=msg.get('key')
                    if key=='cancel':
                        self.cancel(ident)
                        continue
                    if not isinstance(key,str) or key not in self.keys:
                        self.transmit(ident,error='未启用此语音模型')
                        continue
                    if self.job and self.job.is_alive():
                        self.job.join(timeout=.25)
                        if self.job.is_alive():
                            self.transmit(ident,error='语音服务正在使用中，请稍后重试')
                            continue
                    worker=self.services.SpeechWorker()
                    self.job=threading.Thread(target=self.handle,args=(msg,worker),daemon=True)
                    with self.guard:
                        if self.done.is_set():break
                        self.current=(ident,worker)
                        self.job.start()
        except OSError:pass
        finally:
            self.cancel()
            try:self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:pass

    def handle(self,msg,worker):
        key,ident=msg['key'],msg['id']
        try:
            start=time.monotonic()
            with tempfile.TemporaryDirectory(prefix='agentos-voice-') as tmp:
                audio=Path(tmp)/'voice.wav'
                if key=='tts':
                    text=msg.get('text')
                    if not isinstance(text,str) or not 1<=len(text)<=111 or not text.strip() or '\x00' in text:
                        raise ValueError
                    source=Path(tmp)/'text'
                    source.write_text(text,encoding='utf8')
                    plan,reason=accelerator.choose(self.backend,'tts')
                    reply=None
                    if msg.get('stream') is True and plan.path and (network.ROOT/'voice-stream').is_file():
                        import speech_stream
                        reply=speech_stream.generate(self,worker,ident,text,source,audio,plan,reason)
                    if worker.muted:return
                    if reply is None:
                        if worker._synthesize(text,source,audio,plan,reason) is None:return
                        body=voice_link.validate(audio.read_bytes(),24000,150)
                        evidence=dict(worker.synthesis,host=True)
                        reply=dict(audio=base64.b64encode(body).decode(),evidence=evidence)
                    backend=reply['evidence']['backend']
                else:
                    encoded=msg.get('audio')
                    if not isinstance(encoded,str):raise ValueError
                    audio.write_bytes(voice_link.validate(base64.b64decode(encoded,validate=True),16000,25))
                    reply=recognition.transcribe(worker,self.backend,self.small,audio) if key=='whisper' else None
                    if reply is None:
                        with worker.guard:
                            if worker.muted:return
                            worker.player=p=sp.Popen(network.native('asr',key,str(audio)),cwd=self.models,
                                stdout=sp.PIPE,stderr=sp.DEVNULL,text=True)
                        try:text,_=p.communicate(timeout=300)
                        finally:accelerator.stop(p)
                        if p.returncode or len(text)>16000:raise ValueError
                        reply=dict(text=text.strip(),evidence=dict(backend='cpu',device='CPU',
                                   variant='Tiny' if key=='whisper' else '0.6B',matmuls=0))
                    backend=reply['evidence']['backend']
                    if backend!='cpu':
                        print('Whisper Small',backend,'encoder matmuls',reply['evidence']['matmuls'],flush=True)
            if not worker.muted:
                self.transmit(ident,**reply)
                print('个人电脑语音',key,backend,round(time.monotonic()-start,2),'s',flush=True)
        except (OSError,ValueError,EOFError,sp.SubprocessError,wave.Error):
            if not worker.muted:
                try:self.transmit(ident,error='语音处理失败，请检查模型或音频')
                except OSError:pass
        finally:
            with self.guard:self.current=None
