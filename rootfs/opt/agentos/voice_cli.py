"""Offline voice tools. No microphone, speaker, desktop or forwarding to a host."""
import array, contextlib, io, json, os, re, secrets, stat, subprocess, sys, tempfile, wave
from pathlib import Path
import catalog, network, services, accelerator, voice_link, profiles

MODELS={'whisper':'Whisper Tiny','qwen':'Qwen3-ASR','tts':'Qwen3-TTS'}
MAX_BYTES=2*2*48000*25+4096

def configure(parser):
    sub=parser.add_subparsers(dest='action',required=True)
    sub.add_parser('status',help='查看共享模型和本机听写可用性')
    install=sub.add_parser('install',help='确认后下载共享模型')
    install.add_argument('engine',choices=(*MODELS,'small'))
    install.add_argument('--yes',action='store_true',help='明确同意下载指定的共享模型')
    listen=sub.add_parser('transcribe',help='转写 ~/agent 中最多 25 秒的 PCM16 WAV，或从 - 读取')
    listen.add_argument('path')
    listen.add_argument('--engine',choices=('whisper','small','qwen'),default='whisper',help='whisper 默认使用 Tiny，small 优先使用本机显卡，CPU 较慢')
    output=listen.add_mutually_exclusive_group()
    output.add_argument('--text',action='store_true',help='仅输出文字')
    output.add_argument('--compare',action='store_true',help='用本机 Whisper 和 Qwen 依次转写同一段音频，输出两份结果供核对')
    output.add_argument('--compare-with',choices=('whisper','small','qwen'),help='指定第二个本机引擎。例如用 Tiny 先出草稿，再用 --compare-with small 复核。Small 可使用较慢的 CPU。')
    listen.add_argument('--stream',action='store_true',help='与 --compare 或 --compare-with 一起使用。第一份完成后立即输出，每行一条 JSON，第二份失败也保留第一份')
    listen.add_argument('--review',action='store_true',help='在双模型听写结果中标出可逐处核对的差异')
    review=sub.add_parser('review',help='从标准输入核对两份转写，仅输出草稿，不执行内容')
    review.add_argument('--use',type=int,nargs='+',default=[],metavar='N',help='在指定的差异编号处选用第二份文字，编号从 1 开始')
    say=sub.add_parser('synthesize',help='从标准输入读取文字，在 ~/agent 下新建 WAV，- 输出到管道')
    say.add_argument('path')

def local(key):
    return (catalog.STORE/key/'.ready').is_file()

def status():
    try:progress=catalog.rpc()
    except OSError:progress={}
    low=profiles.memory()<services.QWEN_ASR_MIB
    models={}
    for key,title in MODELS.items():
        ready=local(key)
        supported=catalog.supports(key,network.ROOT)
        models[key]=dict(title=title,installed=ready,supported=supported,
            state='已安装' if ready else progress.get(key,'未安装'),
            available=ready and supported and not (key=='qwen' and low))
    models['whisper']['small']=dict(installed=local('small'),supported=catalog.supports('small',network.ROOT))
    return dict(localOnly=True,default='whisper',qwenLowMemory=low,models=models)

@contextlib.contextmanager
def parent(root,name):
    parts=name.split('/')
    if not name.lower().endswith('.wav') or any(not part or part.startswith('.') or any(ord(c)<32 for c in part) for part in parts):
        raise ValueError('请提供 ~/agent 下的相对 WAV 文件名')
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    fd=os.open(root,flags)
    try:
        for part in parts[:-1]:
            child=os.open(part,flags,dir_fd=fd)
            os.close(fd)
            fd=child
        yield fd,parts[-1]
    finally:os.close(fd)

def read_audio(root,name):
    if name=='-':
        raw=sys.stdin.buffer.read(MAX_BYTES+1)
    else:
        with parent(root,name) as (folder,base):
            fd=os.open(base,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=folder)
            with os.fdopen(fd,'rb') as f:
                if not stat.S_ISREG(os.fstat(fd).st_mode):raise ValueError('只接受普通 WAV 文件')
                raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError('请提供 25 秒以内的 WAV 文件')
    try:
        with wave.open(io.BytesIO(raw),'rb') as f:
            channels,depth,rate,count,typ,_=f.getparams()
            if channels not in (1,2) or depth!=2 or typ!='NONE' or not 8000<=rate<=48000:
                raise ValueError('需要 8 至 48 kHz 的单声道或双声道 PCM16 WAV')
            if not 1<=count<=25*rate:raise ValueError('请提供 25 秒以内的录音')
            pcm=f.readframes(count)
            if len(pcm)!=count*channels*2:raise ValueError('录音数据不完整')
    except (EOFError,wave.Error,OverflowError):raise ValueError('无法读取 WAV 音频') from None
    samples=array.array('h',pcm)
    if channels==2:samples=array.array('h',((a+b)//2 for a,b in zip(samples[::2],samples[1::2])))
    if rate!=16000:
        # Average the source interval when downsampling. Interpolate low-rate input.
        def resample(i):
            pos,rem=divmod(i*rate,16000)
            end=(i+1)*rate//16000
            if end>pos+1:return sum(samples[pos:end])//(end-pos)
            return (samples[pos]*(16000-rem)+samples[min(pos+1,count-1)]*rem)//16000
        samples=array.array('h',(resample(i) for i in range(count*16000//rate)))
    if not samples or max(map(abs,samples))<80:raise ValueError('录音过短或没有声音')
    return samples

def render(text,tmp):
    parts=[x.strip() for x in re.findall(r'[^。！？!?\n]{1,110}[。！？!?]?',text) if x.strip()]
    if not parts or len(text)>2400 or '\x00' in text:raise ValueError('请输入 1 至 2400 个字符')
    source,audio=tmp/'text',tmp/'clip.wav'
    worker=services.SpeechWorker()
    plan,reason=accelerator.choose('auto' if network.prefs().get('voiceGpu') is True else 'cpu','tts')
    result=tmp/'result.wav'
    with wave.open(str(result),'wb') as out:
        out.setparams((1,2,24000,0,'NONE','not compressed'))
        for part in parts:
            source.write_text(part)
            plan,reason=worker._synthesize(part,source,audio,plan,reason)
            voice_link.validate(audio.read_bytes(),24000,120)
            with wave.open(str(audio),'rb') as f:out.writeframes(f.readframes(f.getnframes()))
    return result,worker.synthesis.get('backend','cpu')

def publish(folder,base,path):
    tmp='.voice-'+secrets.token_hex(16)
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600,dir_fd=folder)
    try:
        with os.fdopen(fd,'wb') as dst,path.open('rb') as src:
            while block:=src.read(65536):dst.write(block)
            dst.flush()
            os.fsync(dst.fileno())
        os.link(tmp,base,src_dir_fd=folder,dst_dir_fd=folder,follow_symlinks=False)
        os.fsync(folder)
    finally:os.unlink(tmp,dir_fd=folder)

def run(d,root):
    action=d['action']
    emit=lambda obj:print(json.dumps(obj,ensure_ascii=False))
    if action=='status':emit(status());return 0
    if action=='review':
        import speech_review
        emit(speech_review.review(sys.stdin.buffer.read(524289),d['use']))
        return 0
    stream=d.get('stream',False)
    key=d.get('engine','tts')
    other=d.get('compare_with') or ('whisper' if key=='qwen' else 'qwen')
    compare=d.get('compare') or bool(d.get('compare_with'))
    if d.get('review') and not compare:raise ValueError('--review 需要同时指定 --compare 或 --compare-with')
    if stream and not compare:raise ValueError('--stream 需要同时指定 --compare 或 --compare-with')
    if compare and key==other:raise ValueError('请选择两种不同的本机听写模型')
    if action=='install':
        if not d['yes']:
            if not sys.stdin.isatty():raise ValueError('下载需要确认，明确授权后可使用 --yes')
            print(f"下载共享模型 {MODELS.get(key,'Whisper Small')}（约 {catalog.LIMIT[key]} MB）？输入 yes 确认 ",file=sys.stderr,flush=True)
            if sys.stdin.readline().strip()!='yes':return 1
        state=catalog.rpc(install=key)[key]
        emit(dict(engine=key,state=state,installed=local(key)))
        return int(state.startswith('失败'))
    if not local(key):raise ValueError('本机缺少模型，请先运行 agentos voice install '+key)
    path=d['path']
    with tempfile.TemporaryDirectory(prefix='agentos-voice-',dir='/tmp') as folder:
        tmp=Path(folder)
        if action=='transcribe':
            samples=read_audio(root,path)
            audio=tmp/'input.wav'
            with wave.open(str(audio),'wb') as f:
                f.setparams((1,2,16000,0,'NONE','not compressed'))
                f.writeframes(samples.tobytes())
            evidence={}
            def transcribe(engine):
                if engine=='small':
                    import recognition
                    if not catalog.supports('small',network.ROOT):raise ValueError('本机未配备 Whisper Small 运行组件')
                    mode=network.prefs().get('compute','auto')
                    result=recognition.transcribe(mode,catalog.STORE/'small'/'whisper-small-q5_1.bin',
                        audio,contextlib.nullcontext(),lambda proc:None,lambda:False,allow_cpu=True)
                    if not result:raise ValueError('Whisper Small 转写失败，请检查内存和模型，或改用 --engine whisper')
                    text,details=result
                    evidence.update(details)
                    return text
                if engine=='qwen' and profiles.memory()<services.QWEN_ASR_MIB:
                    raise ValueError('内存不足，请单独用 --engine whisper 重试')
                try:text=services.command(network.native('asr',engine,str(audio)))
                except subprocess.SubprocessError:raise ValueError('本地转写失败，请检查模型和内存') from None
                if not text:raise ValueError('没有识别到文字')
                return text
            missing='对照需要两种本机模型，请先运行 agentos voice install '+other
            if compare and not stream and not local(other):raise ValueError(missing)
            try:text=transcribe(key)
            except KeyboardInterrupt:
                if not stream:raise
                return 130
            result=dict(engine=key,text=text,seconds=len(samples)/16000)
            if evidence:result['compute']=evidence.copy()
            evidence.clear()
            def comparison(value):
                item=dict(engine=other,text=value,identical=text==value)
                if d.get('review'):
                    import speech_review
                    item['review']=speech_review.align(text,value)
                if evidence:item['compute']=evidence.copy()
                return item
            if stream:
                def event(kind,**fields):
                    print(json.dumps(dict(event=kind,**fields),ensure_ascii=False),flush=True)
                event('primary',**result)
                try:
                    if not local(other):raise ValueError(missing)
                    value=transcribe(other)
                except KeyboardInterrupt:
                    event('cancelled',engine=other)
                    return 130
                except (ValueError,OSError) as exc:
                    message=str(exc) if isinstance(exc,ValueError) else '无法运行第二个本机引擎'
                    event('error',engine=other,message=message)
                    return 1
                event('comparison',**comparison(value))
                return 0
            if compare:
                value=transcribe(other)
                result['comparison']=comparison(value)
            if d['text']:print(text)
            else:emit(result)
            return 0
        if path=='-' and sys.stdout.isatty():raise ValueError('请将 WAV 输出重定向到管道或指定文件名')
        with (parent(root,path) if path!='-' else contextlib.nullcontext()) as dest:
            if dest:
                try:os.stat(dest[1],dir_fd=dest[0],follow_symlinks=False)
                except FileNotFoundError:pass
                else:raise ValueError('文件已存在，请另取文件名')
            if sys.stdin.isatty():print('请输入朗读文字，按 Ctrl+D 结束。',file=sys.stderr,flush=True)
            raw=sys.stdin.buffer.read(9605)
            if len(raw)>9604:raise ValueError('文字过长')
            audio,backend=render(raw.decode('utf8').strip(),tmp)
            if dest:
                publish(*dest,audio)
                emit(dict(engine=key,backend=backend,path=path,bytes=audio.stat().st_size))
            else:sys.stdout.buffer.write(audio.read_bytes())
    return 0
