"""Whisper Small. Require encoder work on the reported device. CPU needs opt-in."""
import subprocess as sp
import wave
import accelerator, network, profiles

# Measured ~346 MiB for short clips. Keep headroom for the desktop.
CPU_MIN_MIB=640

def transcribe(mode,model,audio,guard,attach,cancelled,*,allow_cpu=False):
    if (mode=='cpu' and not allow_cpu) or cancelled():return None
    with wave.open(str(audio),'rb') as f:
        if (f.getnchannels(),f.getsampwidth(),f.getframerate())!=(1,2,16000):return None
        pcm=f.readframes(25*16000+1)
        if not 0<len(pcm)<=800000:return None
    plan,_=accelerator.choose(mode,'asr')
    for choice in plan.attempts():
        if cancelled():return None
        if not choice.path and (not allow_cpu or profiles.memory()<CPU_MIN_MIB):return None
        device=choice.device if choice.path else 'CPU'
        try:
            args=choice.command('whisper-gpu',str(model),device)
            with guard:
                if cancelled():return None
                p=sp.Popen(args,cwd=network.ROOT/'lib',env=choice.env(),
                    stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL)
                attach(p)
            try:out,_=p.communicate(input=pcm,timeout=50 if choice.path else 180)
            finally:accelerator.stop(p)
            if p.returncode or cancelled():continue
            head,text=out.decode().split('\n',1)
            name,count=head.split()
            if name!=device or int(count)<=0 or len(text)>16000 or not text.strip():continue
            return text.strip(),dict(backend=choice.api,device=choice.label,variant='Small',matmuls=int(count))
        except (ValueError,OSError,sp.SubprocessError):continue
    return None
