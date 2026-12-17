"""Optional host Whisper Small. Keep Tiny available offline, even on GPU hosts."""
import hashlib, os, subprocess as sp, tempfile, urllib.request, wave, http.client
from pathlib import Path
import accelerator, network

SIZE=190085487
SHA='ae85e4a935d7a567bd102fe55afc16bb595bdb618e11b2fc7591bc08120411bb'
URL='https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-small-q5_1.bin'

def checked(path):
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size!=SIZE:return False
        h=hashlib.sha256()
        with path.open('rb') as f:
            while part:=f.read(1024*1024):h.update(part)
        return h.hexdigest()==SHA
    except OSError:return False

def provision(directory,mode,download=False):
    if mode=='cpu':return None
    path=directory/'whisper-small-q5_1.bin'
    if checked(path):return path
    if not download:return None
    plan,_=accelerator.choose(mode,'asr')
    if not plan.path:return None
    print('为显卡准备多语言 Whisper Small，约 181 MiB…',flush=True)
    try:
        with tempfile.TemporaryDirectory(dir=directory,prefix='.whisper-') as tmp:
            dest=Path(tmp)/'model'
            with urllib.request.urlopen(URL,timeout=32) as response,dest.open('xb') as out:
                if not response.url.startswith('https://'):raise ValueError
                remaining=SIZE
                while part:=response.read(1024*1024):
                    remaining-=len(part)
                    if remaining<0:raise ValueError
                    out.write(part)
                out.flush()
                os.fsync(out.fileno())
            if not checked(dest):raise ValueError
            dest.chmod(0o600)
            os.replace(dest,path)
        return path
    except (ValueError,OSError,http.client.HTTPException):
        print('显卡听写模型未就绪，保留 Whisper Tiny。',flush=True)
        return None

def transcribe(worker,mode,model,audio):
    if not model or mode=='cpu' or worker.muted:return None
    with wave.open(str(audio),'rb') as f:pcm=f.readframes(f.getnframes())
    plan,_=accelerator.choose(mode,'asr')
    for choice in plan.attempts():
        if not choice.path or worker.muted:return None
        try:
            args=choice.command('whisper-gpu',str(model),choice.device)
            with worker.guard:
                if worker.muted:return None
                worker.player=p=sp.Popen(args,cwd=network.ROOT/'lib',env=choice.env(),
                    stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL)
            try:out,_=p.communicate(input=pcm,timeout=50)
            finally:accelerator.stop(p)
            if p.returncode or worker.muted:continue
            head,text=out.decode().split('\n',1)
            name,count=head.split()
            if name!=choice.device or int(count)<=0 or len(text)>16000 or not text.strip():continue
            return dict(text=text.strip(),evidence=dict(backend=choice.api,device=choice.label,
                        variant='Small',matmuls=int(count)))
        except (ValueError,OSError,sp.SubprocessError):continue
    return None
