"""Personal desktop services. Shared weights never receive writable user data."""
import array, json, os, re, signal, socket, subprocess as sp, tempfile, threading, time, wave
from pathlib import Path
import catalog,network,urllib.request,localtime_config,accelerator
from network import native,prefs,save,folder
from catalog import STORE
import voice_link,profiles

# Qwen3-ASR peaked at 1534 MiB in a short-utterance test. Leave
# additional room for longer recordings and the live desktop.
QWEN_ASR_MIB=1792
def qwen_asr_low():
    return 'qwen' not in voice_link.enabled() and profiles.memory()<QWEN_ASR_MIB

def check_asr_memory(key):
    if key=='qwen' and qwen_asr_low():
        raise ValueError('可用内存不足，无法使用 Qwen 听写。请用 Whisper 或直接输入文字。')

def installed(key):return (STORE/key/'.ready').is_file() or key in voice_link.enabled()
def require(key):
    if not installed(key):raise ValueError('请在系统设置的「模型」中下载对应模型')
def command(args,timeout=600):
    return sp.run(args,cwd=STORE,timeout=timeout,check=True,text=True,stdout=sp.PIPE,stderr=sp.DEVNULL).stdout.strip()
def transcribe(path,key):
    require(key)
    check_asr_memory(key)
    if key in voice_link.enabled():return voice_link.listen(key,Path(path),lambda:False)
    try:return command(native('asr',key,str(path)))
    except (OSError,sp.SubprocessError):raise ValueError('识别失败，请检查模型和内存')
def tts(text,path,source=None,plan=None,binary='llama-tts'):
    require('tts')
    model=STORE/'tts'
    lang='zh' if re.search(r'[\u3400-\u9fff]',text) else 'en'
    engine=plan.command if plan else native
    gpu=['--verbosity','4',*plan.options()] if plan and plan.path else ['-ngl','0']
    return engine(binary,'-m',str(model/'tts.gguf'),'-mm',str(model/'mmproj.gguf'),
        '-s','43' if lang=='zh' and len(text.strip())<=4 else '42','-fit','off','--no-repack',
        '-c','512' if len(text.encode())<=180 else '2048','-b','64','-ub','64',
        '--tts-lang',lang,'-t','2',*gpu,*(['-f',str(source)] if source else ['-p',text]),'-o',str(path))

class Capture:
    def __init__(self,path,key):
        self.path=path
        self.key=key
        self.process=None
        self.started=time.monotonic()
        self.finishing=False
        self.discard=False
        self.preview_key=None
        self.preview=''
        self.use_first=False
        self.keep=False

    def meter(self):
        if self.finishing:return dict(stage='transcribing')
        level=0
        # arecord writes mono signed 16-bit PCM. Sample the tail, never send audio to the UI.
        try:
            with self.path.open('rb') as stream:
                size=os.fstat(stream.fileno()).st_size
                length=min(3200,max(0,size-44)//2*2)
                stream.seek(size-size%2-length)
                samples=array.array('h',stream.read(length))
            peak=max(map(abs,samples),default=0)
            if peak>=180:level=min(100,round(100*(peak/20000)**.5))
        except OSError:pass
        elapsed=min(25,round(time.monotonic()-self.started,2))
        return dict(stage='recording',level=level,seconds=elapsed,ended=self.process.poll() is not None)

class SpeechWorker:
    def __init__(self):
        self.guard=threading.RLock()
        self.player=None
        self.reading=''
        self.reader=None
        self.muted=False
        self.synthesis=None
        self.recognition={}

    def _listen(self,key,path,cancelled):
        def report(status):
            self.recognition[key]=status
        return voice_link.listen(key,path,cancelled,report)

    def silence(self):
        with self.guard:
            self.muted=True
            if self.reader:self.reader.silence()
            if self.player and self.player.poll() is None:self.player.kill()

    def _synthesize(self,chunk,source,audio,plan,reason):
        for pick in plan.attempts():
            audio.unlink(missing_ok=True)
            ev=accelerator.Evidence()
            try:
                with self.guard:
                    if self.muted:return None
                    self.reading='preparing'
                    self.player=p=sp.Popen(tts(chunk,audio,source,pick),env=pick.env(),cwd=network.ROOT/'lib',
                                           stdout=sp.DEVNULL,stderr=sp.PIPE)
                reader=ev.follow(p)
                try:code=p.wait(300 if pick.path else 750)
                finally:accelerator.stop(p)
                reader.join(timeout=2)
                if self.muted:return None
                if not code and (not pick.path or ev.layers):
                    with wave.open(str(audio),'rb') as w:
                        if w.getnframes()<1 or w.getframerate()<8000:raise ValueError('音频无效')
                    self.synthesis=ev.status(pick,reason)
                    return pick,reason
            except (OSError,EOFError,wave.Error,sp.SubprocessError,ValueError):pass
            if self.muted:return None
            reason='已使用通用 CUDA' if pick.module else 'GPU 合成失败，已切换 CPU'
        raise ValueError('语音合成失败，请检查模型和内存')

class Session(SpeechWorker):
    def __init__(self):
        super().__init__()
        self.runtime=Path(os.environ['XDG_RUNTIME_DIR'])
        self.take=None
        from voice_replay import Replay
        self.replay=Replay(self)
        self.trial=Path('/run/agentos/trial').exists()
        import adapt
        self.tools=adapt.Tools(self)
        settings=prefs()
        self.compute_mode=settings.get('compute','auto')
        minutes=settings.get('modelIdle',5)
        self.idle_seconds=60*(minutes if type(minutes)==int and minutes in (0,1,5,15,30) else 5)
        self.chat=None
        self.host=None
        self.link_mode=('shared' if Path('/run/agentos/chat-shared').is_file() else
                        'personal' if Path('/run/agentos/host-chat').is_file() else None)
        self.chat_lock=threading.Lock()
        self.gpu_check_lock=threading.Lock()
        self.abort=threading.Event()
        self.device_lock=threading.Lock()
        self.downloads=accelerator.Downloads(self.abort)
        self.compute=None
        self.loading=False
        self.claw=network.Claw()
        self.error=''
    def start(self):
        if prefs()['mode']=='claw':
            try:self.claw.start()
            except Exception as e:self.error=str(e)
        if (Path('/run/agentos/host-chat').exists() or Path('/run/agentos/chat-shared').exists()):
            import chat_link
            if chat_link.enabled():
                try:
                    self.host=chat_link.Guest(self)
                    info=self.host.call('state')
                    print('AgentOS | private host connected',info['chat']['backend'],flush=True)
                except (ValueError,OSError):self.error='个人电脑上的模型暂时不可用'
                return
        config=Path.home()/'.freehand/config.json'
        try:address=json.loads(config.read_text()).get('api_base')
        except (ValueError,OSError):return
        if address=='http://127.0.0.1:17418/v1' and any(installed(k) for k in profiles.BY_KEY):
            def resume():
                try:self.start_chat(wait=True)
                except (OSError,ValueError) as e:self.error=str(e)
            threading.Thread(target=resume,daemon=True).start()
    def selected_chat(self,probe=False):
        key=prefs().get('chatModel')
        if key not in profiles.CHOICES or not installed(profiles.CHOICES[key].key):
            available=[pr for pr in profiles.CHOICES.values() if installed(pr.key)]
            mode=prefs().get('compute','auto') if probe else 'cpu'
            return profiles.rank(mode,accelerator.check_gpu,profiles.memory(),available)
        return profiles.CHOICES[key]

    def start_chat(self,wait=False,choice=None):
        if choice is not None and (not isinstance(choice,str) or choice not in profiles.CHOICES):
            raise ValueError('无效的对话模型')
        if self.host:
            result=self.host.call('selectChat',choice) if choice else self.host.call('state')
            if isinstance(result,dict) and result.get('error'):raise ValueError(result['error'])
            return
        if not self.chat_lock.acquire(False):raise ValueError('正在加载模型，请稍候')
        try:
            desired=profiles.CHOICES[choice] if choice else self.selected_chat(probe=True)
            require(desired.key)
            running=self.chat and self.chat.poll() is None
            if running and self.chat.profile==desired:return
            self.loading=True
            model=profiles.ready_model(STORE/desired.key/'chat.gguf',desired)
            if running:self.chat.switch(model)
            else:
                if self.chat:accelerator.stop(self.chat)
                self.chat=None
                self.compute=None
                accelerator.start(self,model,prefs().get('compute','auto'))
            if choice:
                settings=prefs()
                settings['chatModel']=choice
                save(settings)
        finally:
            self.loading=False
            self.chat_lock.release()
    def close(self):
        self.abort.set()
        self.replay.drop()
        self.audio('cancel',{})
        self.audio('silence',{})
        if self.host:self.host.close()
        with self.chat_lock:accelerator.stop(self.chat)
        self.claw.close()

    def _clear_capture(self,take):
        with self.guard:
            if self.take is take:self.take=None
            take.path.unlink(missing_ok=True)

    def _start_capture(self,once=None,keep=False):
        if once is not None and (once not in ('whisper','qwen') or once in voice_link.enabled()):
            raise ValueError('重说时请选择本机已安装的听写模型')
        key=once if once is not None else prefs()['speech']
        check_asr_memory(key)
        require(key)
        with self.guard:
            if self.abort.is_set():raise ValueError('会话已关闭')
            if self.take:raise ValueError('已有听写在进行')
            if self.reading:raise ValueError('请先停止朗读')
            self.replay.drop()
            if self.replay.run:raise ValueError('回听正在结束，请稍后再试')
            with tempfile.NamedTemporaryFile(dir=self.runtime,suffix='.wav',delete=False) as f:
                take=Capture(Path(f.name),key)
                take.keep=keep is True and key not in voice_link.enabled() and prefs().get('voiceReplay') is True
            try:
                take.process=sp.Popen(['arecord','-q','-D','default','-c','1','-r','16000','-f','S16_LE','-t','wav','-d','25',str(take.path)],stderr=sp.DEVNULL,umask=0o077)
            except OSError:
                take.path.unlink(missing_ok=True)
                raise ValueError('未能启动录音设备')
            self.take=take
        time.sleep(.27)
        with self.guard:
            if self.take is not take:return False
            if take.process.poll() is not None:
                self._clear_capture(take)
                raise ValueError('没有可用的麦克风，请检查输入设备')
        return True

    def _small_asr(self,key):
        return (key=='whisper' and (self.compute_mode!='cpu' or prefs().get('smallCpu') is True)
                and installed('small')
                and catalog.supports('small',network.ROOT))

    def _recognize(self,key,path,take=None,*,local_only=False,variant=None,pass_fds=()):
        def cancelled():
            return self.abort.is_set() or ((take.discard or take.use_first) if take else self.muted)
        def attach(p):
            if take:take.process=p
            else:self.player=p
        if key in voice_link.enabled():
            if local_only:raise ValueError('听写对照仅使用本机模型')
            return self._listen(key,path,cancelled)
        check_asr_memory(key)
        if variant=='small' or (variant!='tiny' and self._small_asr(key)):
            if variant=='small' and not self._small_asr(key):
                raise ValueError('Whisper Small 未就绪')
            import recognition
            result=recognition.transcribe(self.compute_mode,STORE/'small'/'whisper-small-q5_1.bin',
                                          path,self.guard,attach,cancelled,allow_cpu=prefs().get('smallCpu') is True)
            if cancelled():return ''
            if result:
                value,self.recognition[key]=result
                return value
            if variant=='small':
                # Never compare the Tiny draft to a second pass of Tiny.
                raise ValueError('Whisper Small 无法完成核对')
        with self.guard:
            if cancelled():return ''
            p=sp.Popen(native('asr',key,str(path)),cwd=STORE,pass_fds=pass_fds,stdout=sp.PIPE,stderr=sp.DEVNULL,text=True)
            attach(p)
        try:text=p.communicate(timeout=600)[0].strip()
        finally:accelerator.stop(p)
        if cancelled():return ''
        if p.returncode:raise ValueError('识别失败，请检查模型和内存')
        if key=='whisper':self.recognition[key]=dict(backend='cpu',variant='Tiny',device='CPU')
        return text

    def _finish_capture(self,cancel,compare=False,preview_key=None):
        with self.guard:
            take=self.take
            if not take:return ''
            if cancel:
                take.discard=True
                if take.process.poll() is None:take.process.kill()
            if take.finishing:return ''
            take.finishing=True
            p=take.process
        try:
            stopped=p.poll() is not None
            if not stopped and not cancel:p.send_signal(signal.SIGINT)
            p.wait(6)
            if take.discard:return ''
            # A deliberate SIGINT may yield a nonzero status and still finalize a valid WAV.
            size=take.path.stat().st_size
            if (stopped and p.returncode) or (size<=44 and time.monotonic()-take.started>=1):
                raise ValueError('麦克风未能读取声音，请检查输入设备和录音权限')
            if size<5000:raise ValueError('录音过短，请再试一次')
            with wave.open(str(take.path)) as w:
                samples=array.array('h',w.readframes(w.getnframes()))
            if max(map(abs,samples),default=0)<180:raise ValueError('没有听到声音，请检查麦克风')
            pair=prefs() if compare else {}
            two_sizes=(pair.get('voiceCompare') is True and take.key=='whisper'
                       and pair.get('voicePeer')=='small' and 'whisper' not in voice_link.enabled())
            if two_sizes:
                text=self._recognize('whisper',take.path,take,local_only=True,variant='tiny')
            else:
                text=self._recognize(take.key,take.path,take)
            if take.discard or self.abort.is_set():return ''
            if not compare or not text:return self.replay.keep(take,text) if take.keep else text
            # The original capture is unlinked in finally, including after opt-in replay.
            result=dict(engine=take.key,text=text)
            other='small' if two_sizes else ('qwen' if take.key=='whisper' else 'whisper')
            if two_sizes:result['variant']='Tiny'
            if pair.get('voiceCompare') is not True or voice_link.enabled().intersection({take.key,other}):
                return dict(result,notice='仅使用当前模型。听写对照需要两种本机模型。')
            try:
                require(other)
                check_asr_memory(other)
                if isinstance(preview_key,str) and re.fullmatch('[0-9a-f]{32}',preview_key):
                    with self.guard:
                        take.preview_key=preview_key
                        take.preview=text
                if two_sizes:
                    value=self._recognize('whisper',take.path,take,local_only=True,variant='small')
                else:
                    value=self._recognize(other,take.path,take,local_only=True)
                if take.discard or self.abort.is_set():return ''
                if take.use_first:return self.replay.keep(take,result) if take.keep else result
                if not value:raise ValueError('没有识别到文字')
                import speech_review
                result['comparison']=dict(engine=other,text=value,identical=text==value,
                                          review=speech_review.align(text,value))
            except (OSError,ValueError,sp.SubprocessError):
                if take.discard or self.abort.is_set():return ''
                if take.use_first:return self.replay.keep(take,result) if take.keep else result
                result['notice']=('Small 未能完成复核，已保留 Tiny 草稿。请检查显卡、内存或 CPU 设置。' if two_sizes else
                                  '对照未完成，已保留第一份听写。请检查本机模型与可用内存。')
            return self.replay.keep(take,result) if take.keep else result
        except (wave.Error,EOFError,OSError,sp.SubprocessError):
            if take.discard:return ''
            raise ValueError('无法完成听写，请检查输入设备后重试')
        finally:
            if p.poll() is None:p.kill();p.wait()
            self._clear_capture(take)

    def _compare_speech(self,audio,keys):
        linked=voice_link.enabled()
        if linked.intersection(keys) or any(self._small_asr(key) for key in keys):
            # Both the private host channel and whisper.cpp use mono PCM16 at 16 kHz.
            voice_link.validate(audio.read_bytes(),24000,25)
            with wave.open(str(audio),'rb') as f:data=array.array('h',f.readframes(f.getnframes()))
            samples=array.array('h')
            for i in range(0,len(data)-2,3):
                a,b,c=data[i:i+3]
                samples.extend(((2*a+b)//3,(b+2*c)//3))
            audio=audio.with_name('check.wav')
            with wave.open(str(audio),'wb') as f:
                f.setparams((1,2,16000,0,'NONE','not compressed'))
                f.writeframes(samples.tobytes())
        results=[]
        for key in keys:
            if self.muted or self.abort.is_set():return 'stopped'
            start=time.monotonic()
            item=dict(model=key,host=key in linked)
            try:
                value=self._recognize(key,audio)
                if value:item.update(self.recognition.get(key,{}))
                if not value:raise ValueError()
                item.update(text=value[:180],ms=round(1000*(time.monotonic()-start)))
            except (OSError,ValueError,sp.SubprocessError):
                item['error']='听写未完成'
            if self.muted or self.abort.is_set():return 'stopped'
            results.append(item)
        return dict(source='你好，欢迎使用智能桌面。',results=results)

    def _play(self,chunks,tmp,hosted,plan,reason):
        """One synthesizer, one player, and at most one sentence ahead."""
        import queue,select
        events=queue.SimpleQueue()
        permit=threading.Semaphore(1)
        worker=SpeechWorker()
        stopped=threading.Event()
        def cancelled():
            return stopped.is_set() or self.muted or self.abort.is_set()
        def receive(pcm):
            if cancelled():raise InterruptedError()
            events.put(('pcm',pcm,time.monotonic()))
        def produce():
            nonlocal plan,reason
            try:
                source=tmp/'text'
                for i,chunk in enumerate(chunks):
                    permit.acquire()
                    if cancelled():return
                    audio=tmp/('speech-%d.wav'%i)
                    if hosted:
                        evidence=voice_link.speak(chunk,audio,cancelled,receive)
                        if evidence is None:return
                    else:
                        source.write_text(chunk)
                        result=worker._synthesize(chunk,source,audio,plan,reason)
                        if result is None:return
                        plan,reason=result
                        evidence=worker.synthesis
                    events.put(('end',audio,evidence))
            except Exception as exc:
                events.put(('error',exc,None))
            finally:events.put(('closed',None,None))

        def open_player(path=None):
            args=['aplay','-q']
            if path:args.append(str(path))
            else:args.extend(['-t','raw','-r','24000','-c','1','-f','S16_LE'])
            with self.guard:
                if cancelled():raise InterruptedError()
                p=sp.Popen(args,cwd=STORE,stdin=sp.DEVNULL if path else sp.PIPE,
                           stdout=sp.DEVNULL,stderr=sp.DEVNULL)
                self.player=p
                self.reading='playing'
            permit.release()
            return p

        def feed(p,pcm):
            fd=p.stdin.fileno()
            os.set_blocking(fd,False)
            view=memoryview(pcm)
            limit=time.monotonic()+12
            while view:
                if cancelled():raise InterruptedError()
                if time.monotonic()>limit:raise TimeoutError()
                if not select.select([],[fd],[],.1)[1]:continue
                try:n=os.write(fd,view)
                except BlockingIOError:continue
                if not n:raise BrokenPipeError()
                view=view[n:]
                limit=time.monotonic()+12

        with self.guard:
            if cancelled():return 'stopped'
            self.reader=worker
        thread=threading.Thread(target=produce,daemon=True)
        thread.start()
        p=None
        try:
            for _ in chunks:
                pending=bytearray()
                last=None
                previous=0
                while True:
                    if cancelled():return 'stopped'
                    try:kind,value,meta=events.get(timeout=.1)
                    except queue.Empty:continue
                    if kind=='closed':raise ValueError('朗读未完成')
                    if kind=='error':raise value
                    if kind=='end':
                        self.synthesis=meta
                        if p is None:
                            if pending:
                                p=open_player()
                                feed(p,pending)
                            elif value.is_file():p=open_player(value)
                            else:raise ValueError('朗读音频不完整')
                        if p.stdin:p.stdin.close()
                        if p.wait(timeout=750) and not cancelled():raise ValueError('无法播放，请检查输出设备')
                        with self.guard:
                            p=self.player=None
                            self.reading='preparing'
                        value.unlink(missing_ok=True)
                        break
                    if p is not None:
                        feed(p,value)
                        continue
                    # Begin with a cushion. If synthesis lags, build more audio
                    # before feeding ALSA rather than pausing between packets.
                    pending.extend(value)
                    if last is not None and meta-last < previous*.90 and len(pending)>=38400:
                        p=open_player()
                        feed(p,pending)
                        pending.clear()
                    last=meta
                    previous=len(value)/48000
            return 'stopped' if cancelled() else 'finished'
        except (OSError,sp.SubprocessError,ValueError):
            if cancelled():return 'stopped'
            raise
        finally:
            stopped.set()
            worker.silence()
            permit.release()
            accelerator.stop(p)
            if p and p.stdin:p.stdin.close()
            thread.join()
            with self.guard:self.reader=None


    def _read(self,text,compare=()):
        require('tts')
        chunks=[s for s in re.findall(r'[^。！？!?\n]{1,110}[。！？!?]?',text) if s.strip()]
        if not chunks or len(text)>2400:raise ValueError('请选择 1 至 2400 个字符朗读')
        with self.guard:
            if self.abort.is_set():raise ValueError('会话已关闭')
            if self.take:raise ValueError('请先完成听写')
            if self.replay.run or self.reading:raise ValueError('请先停止上一次朗读或回听')
            self.muted=False
            self.reading='preparing'
        try:
            with tempfile.TemporaryDirectory(dir=self.runtime) as tmp:
                audio=Path(tmp)/'speech.wav'
                source=Path(tmp)/'text'
                hosted='tts' in voice_link.enabled()
                started=time.monotonic()
                plan,reason=None,''
                if not hosted:plan,reason=accelerator.choose('auto' if prefs().get('voiceGpu') is True else 'cpu','tts')
                self.synthesis=None
                if not compare:return self._play(chunks,Path(tmp),hosted,plan,reason)
                if hosted:
                    self.synthesis=voice_link.speak(chunks[0],audio,lambda:self.muted or self.abort.is_set())
                    if self.synthesis is None:return 'stopped'
                else:
                    source.write_text(chunks[0])
                    if self._synthesize(chunks[0],source,audio,plan,reason) is None:return 'stopped'
                elapsed=round(1000*(time.monotonic()-started))
                report=self._compare_speech(audio,compare)
                if isinstance(report,dict) and self.synthesis:
                    report['synthesis']={k:self.synthesis.get(k) for k in ('backend','device','layers','host')}
                    report['synthesis']['ms']=elapsed
                return report
        except (OSError,sp.SubprocessError):
            raise ValueError('无法完成朗读，请检查语音组件')
        finally:
            with self.guard:
                self.reading=''
                self.player=None

    def audio(self,op,d):
        if op=='voiceCheck':
            keys=[k for k in ('whisper','qwen') if installed(k)]
            if not keys:raise ValueError('请先准备一种听写模型')
            return self._read('你好，欢迎使用智能桌面。',keys)
        if op=='mic':return self._start_capture(d.get('once'),d.get('keep'))
        if op=='voiceReplay':return self.replay.handle(d)
        if op in ('listen','cancel'):return self._finish_capture(op=='cancel',d.get('compare') is True,d.get('previewKey'))
        if op=='speak':return self._read(d['text'].strip())
        with self.guard:
            if op=='silence':
                self.silence()
                return
            if op in ('voiceState','useFirst'):
                take=self.take
                # The preview is scoped to the current desktop request. Status queries stay text-free.
                matched=take and take.preview_key and take.preview_key==d.get('previewKey') and not take.discard
                if op=='useFirst':
                    if not matched or take.use_first:return False
                    take.use_first=True
                    if take.process.poll() is None:take.process.kill()
                    return True
                if matched:return dict(stage='transcribing',preview=take.preview)
                if take:return take.meter()
                return dict(stage=self.reading or 'idle')
    def needs_local_model(self,sid):
        if not self.link_mode or self.host or (self.chat and self.chat.poll() is None):return False
        base=Path.home()/'.freehand'
        if sid is not None:
            if not isinstance(sid,str) or not re.fullmatch('[A-Za-z0-9_-]{1,96}',sid):
                raise ValueError('会话标识无效')
            base=base/'sessions'/sid
        try:
            file=base/'config.json'
            if not file.is_file() or file.stat().st_size>1048576:return False
            config=json.loads(file.read_text())
        except (OSError,ValueError,RecursionError):return False
        return isinstance(config,dict) and config.get('api_base')=='http://127.0.0.1:17418/v1'

    def comparison_tasks(self):
        import comparison
        with self.device_lock:
            if not hasattr(self,'tasks'):self.tasks=comparison.Tasks(self.abort)
            return self.tasks

    def dispatch(self,op,d):
        if op.startswith('piDesk'):
            import pi_desktop
            with self.device_lock:
                if not hasattr(self,'pi_desk'):self.pi_desk=pi_desktop.Desk(self)
            return self.pi_desk.handle(op,d)
        if op=='voiceAlign':
            import speech_review
            a,b=d.get('primary'),d.get('alternative')
            if not all(isinstance(t,str) and 0<len(t)<=16000 for t in (a,b)):raise ValueError('请检查听写文字长度')
            return speech_review.align(a,b)
        if op=='webSearch':
            import web_search
            with self.device_lock:
                if not hasattr(self,'web_search'):self.web_search=web_search.Session(self.abort)
            return self.web_search.handle(d)
        if op=='comparison':return self.comparison_tasks().handle(d)
        if op=='hardware':
            import device_center
            with self.device_lock:
                if not hasattr(self,'hardware'):self.hardware=device_center.Center()
            return self.hardware.handle(d)
        if op=='needsLocalModel':return self.needs_local_model(d.get('session'))
        if op.startswith('adapt'):return self.tools.handle(op,d)
        if op in ('apps','appManage','appProgress'):
            import apps
            return apps.manage(op,d)
        if op=='state':
            try:models=catalog.rpc()
            except OSError:models={k:'已安装' if installed(k) else '服务未就绪' for k in catalog.ASSETS}
            for key in catalog.ENGINES:
                if not catalog.supports(key,network.ROOT):models[key]='暂不支持'
            linked=voice_link.enabled()
            for key in linked:models[key]='已安装'
            if self.trial:models={k:'安装后下载' for k in models}
            active=bool(self.chat and self.chat.poll() is None)
            acceleration=dict(linkMode=self.link_mode,mode=self.compute_mode,idleMinutes=self.idle_seconds//60,
                packages=self.downloads.state(),loading=self.loading,chat=self.compute if active else None,tts=self.synthesis,recognition=self.recognition.copy())
            if not self.host:
                acceleration['profile']=profiles.details(getattr(self.chat,'profile',None) if active else None)
                acceleration['profile']['preferred']=self.selected_chat().name
            if self.host:
                acceleration.update(host=True,engines=[],shared=Path('/run/agentos/chat-shared').exists())
                try:
                    acceleration.update(self.host.call('state'))
                    remote=acceleration.get('profile')
                    if remote:
                        models.update(remote['models'])
                        acceleration['loading']=remote.get('loading',False)
                    else:
                        models.update({k:'已安装' if k=='chat' else '暂不支持' for k in profiles.BY_KEY})
                    active=True
                except ValueError:
                    acceleration.update(disconnected=True)
                    models.update({k:'连接中断' for k in profiles.BY_KEY})
            return dict(trial=self.trial,qwenAsrLow=qwen_asr_low(),speechHost=sorted(linked),time=localtime_config.report(),hasClaw=os.access(network.ROOT/'ClawVPNCore',os.X_OK),user=os.environ['USER'],owner=os.getuid()==1000,prefs=prefs(),models=models,
                shared=network.shared(),active=os.getenv('https_proxy',''),error=self.error,
                claw=bool(self.claw.process and self.claw.process.poll() is None),
                acceleration=acceleration,chat=active)
        if op=='gpuCheck':
            if not self.gpu_check_lock.acquire(False):raise ValueError('正在检测显卡，请稍候')
            try:
                if self.host:return self.host.call('probe')
                profile=profiles.CHOICES.get(d.get('choice')) or getattr(self.chat,'profile',None) or self.selected_chat()
                return accelerator.check_gpu(self.compute_mode,profile.key)
            finally:self.gpu_check_lock.release()
        if op=='sleepChat':
            if self.host:return self.host.call('sleep')
            if not self.chat or self.chat.poll() is not None:return 'inactive'
            if self.compute and self.compute.get('sleeping'):return 'sleeping'
            return 'requested' if self.chat.sleep_if_idle() else 'busy'
        if self.trial and op in ('accelerator','download'):raise ValueError('请安装系统后再下载')
        if op=='accelerator':return self.downloads.start(d['api'])
        if op=='download':
            if self.host and d['key'] in profiles.BY_KEY:
                result=self.host.call('getChat',d['key'])
                if result.get('error'):raise ValueError(result['error'])
                return self.dispatch('state',{})['models']
            return catalog.rpc(install=d['key'])
        if op=='preference':
            p=prefs()
            for k,v in d.items():
                if k in ('desktop','auto','setupDone','voiceGpu','voiceCompare','smallCpu','voiceReplay') and type(v)==bool:p[k]=v
                elif k=='setupStep' and type(v)==int and 0<=v<=3:p[k]=v
                elif k=='modelIdle' and type(v)==int and v in (0,1,5,15,30):p[k]=v
                elif k=='compute' and v in ('auto','cpu','cuda','vulkan'):p[k]=v
                elif k=='speech' and v in ('whisper','qwen'):p[k]=v
                elif k=='voicePeer' and v in ('qwen','small'):p[k]=v
                else:raise ValueError('无效的选项')
            if self.host and ('compute' in d or 'modelIdle' in d):
                if len(d)!=1:raise ValueError('每次仅设置一个选项')
                if 'compute' in d:self.host.call('mode',d['compute'])
                else:self.host.call('idle',d['modelIdle'])
                return p
            save(p)
            if d.get('voiceReplay') is False:
                with self.guard:
                    if self.take:self.take.keep=False
                    self.replay.drop()
            if 'modelIdle' in d:self.idle_seconds=60*p['modelIdle']
            if 'compute' in d:self.compute_mode=p['compute']
            return p
        if op=='network':
            mode=d['mode']
            if mode not in ('manual','direct','system','claw'):raise ValueError('请选择代理模式')
            endpoint=network.catalog.proxy(d['endpoint'].strip()) if mode=='manual' else ''
            if mode=='manual' and not endpoint:raise ValueError('请输入代理地址')
            if mode=='claw':
                if not os.access(network.ROOT/'ClawVPNCore',os.X_OK):raise ValueError('当前系统未配备 ClawVPN')
                if d['profile'].strip():network.profile(d['profile'])
                self.claw.start()
            else:self.claw.close()
            p=prefs();p.update(mode=mode,endpoint=endpoint);save(p);self.error=''
            network.invalidate_check()
            return network.apply(os.environ)
        if op=='systemProxy':
            result=catalog.rpc(system=d['value'].strip())
            network.invalidate_check()
            return result
        if op=='useChat':return self.start_chat(wait=True,choice=d.get('choice'))
        if op in ('mic','cancel','listen','speak','silence','voiceState','useFirst','voiceCheck','voiceReplay'):return self.audio(op,d)
        import workspace
        return workspace.dispatch(op,d)
