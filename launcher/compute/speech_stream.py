"""Read bounded PCM packets from the local Qwen3 process, forwarding each only once."""
import base64, os, select, struct, subprocess as sp, time
import accelerator, network

def take(stream,n,until,worker):
    buf=bytearray()
    while len(buf)<n:
        if worker.muted or time.monotonic()>until:raise TimeoutError()
        if not select.select([stream],[],[],.1)[0]:continue
        data=os.read(stream.fileno(),n-len(buf))
        if not data:raise EOFError()
        buf.extend(data)
    return bytes(buf)

def generate(bridge,worker,ident,text,source,audio,plan,reason):
    """Permit full-file fallback only before sending the first packet."""
    sent=0
    ev=accelerator.Evidence()
    try:
        args=bridge.services.tts(text,audio,source,plan,binary='voice-stream')
        with worker.guard:
            if worker.muted:return None
            worker.player=p=sp.Popen(args,env=plan.env(),cwd=network.ROOT/'lib',stdout=sp.PIPE,stderr=sp.PIPE)
        reader=ev.follow(p)
        try:
            deadline=time.monotonic()+300
            with p.stdout:
                while True:
                    count,=struct.unpack('<I',take(p.stdout,4,deadline,worker))
                    if not count:break
                    if count%2 or count>131072 or sent+count//2>24000*150:raise ValueError()
                    pcm=take(p.stdout,count,deadline,worker)
                    if not ev.layers or ev.layers[0]!=ev.layers[1]:raise ValueError()
                    if worker.muted:return None
                    offset=sent
                    sent+=count//2
                    bridge.transmit(ident,offset=offset,pcm=base64.b64encode(pcm).decode('ascii'))
                if not sent or p.wait(timeout=8):raise ValueError()
        finally:
            accelerator.stop(p)
            reader.join(timeout=2)
        worker.synthesis=ev.status(plan,reason)
        return dict(frames=sent,evidence=dict(worker.synthesis,host=True))
    except (EOFError,OSError,sp.SubprocessError,ValueError) as exc:
        if worker.muted:return None
        if sent:raise ValueError('朗读中断') from exc
        return None

