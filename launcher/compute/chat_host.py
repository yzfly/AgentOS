"""Launch an isolated QEMU model channel backed by the user's private engine."""
import contextlib, socket, threading, select
import quickchat
from profiles import profile
import catalog,profiles
from chat_link import Wire, FIELDS, ROUTES, STREAMS, LIMIT, CHUNK, encode, decode

class Host:
    port="org.agentos.chat"
    def __init__(self,state):
        self.state=state
        self.select_lock=threading.Lock()
        self.peer,self.vm=socket.socketpair()
        self.wire=Wire(self.peer.fileno())
        self.jobs={}
        self.lock=threading.Lock()
        self.probe=threading.Lock()
        self.thread=threading.Thread(target=self.wire.listen,args=(self.receive,),daemon=True)
        self.thread.start()

    def launch(self,cmd,env,speech=None):
        import subprocess
        fd=self.vm.fileno()
        args=[*cmd,'-chardev','socket,id=hostchat,fd='+str(fd),'-device','virtio-serial-pci',
              '-device','virtserialport,chardev=hostchat,name='+self.port]
        fds=(fd,)
        try:
            if speech is not None:
                if self.port!='org.agentos.chat':
                    raise ValueError('共享模式不能使用个人语音通道')
                other=speech.child.fileno()
                fds+=(other,)
                args.extend(['-chardev','socket,id=hostvoice,fd='+str(other),
                             '-device','virtserialport,chardev=hostvoice,name=org.agentos.speech',
                             '-fw_cfg','name=opt/agentos/speech,string='+':'.join(speech.keys)])
            return subprocess.Popen(args,env=env,pass_fds=fds)
        finally:
            self.vm.close()
            if speech is not None:speech.child.close()

    def close(self):
        self.wire.stop.set()
        self.thread.join()
        self.vm.close()
        self.peer.close()
        with self.lock:
            jobs=list(self.jobs.values())
            self.jobs.clear()
        for job in jobs:job[2].set()

    def report(self):
        state=self.state
        if not state.chat or state.chat.poll() is not None:raise OSError
        raw=state.compute or {}
        # The relay queues a request just before the idle worker sees its wake event.
        if state.chat.count and raw.get('sleeping'):
            raw=dict(raw,sleeping=False,waking=True)
        chat={k:raw[k] for k in FIELDS if k in raw}
        if chat.get('layers') and profile(getattr(state,'chat_model',None)).name!='0.6b':
            chat['device']=str(chat['device'])+' · '+profile(state.chat_model).title
        warming=raw.get('warmingBackend') if raw.get('preparing') else None
        if warming in ('cuda','vulkan'):
            chat['warmingBackend']=warming
        # Installed 0.15 desktops display 'CUDA' for the legacy preparing flag.
        # For Vulkan they can render the actual CPU status and reason instead.
        if warming=='vulkan':chat['preparing']=False
        current=profile(getattr(state,'chat_model',None))
        locked=self.port!='org.agentos.chat'
        info=profiles.details(current,locked)
        # Shared login grants use of the current model, not management of the host cache.
        info.update(models={p.key:('已安装' if p==current else '暂不支持' if locked else
                              '已安装' if profiles.cached(p).is_file() else catalog.status.get(p.key,'未安装'))
                            for p in profiles.CHOICES.values()},
                    loading=self.select_lock.locked(),preferred=current.name)
        if locked:info.update(ramMiB=None,lowMemory=False)
        return dict(chat=chat,profile=info,mode=state.compute_mode,
                    idleMinutes=state.idle_seconds//60,inUse=bool(state.chat.count or warming=='vulkan'),
                    engines=state.engines)

    def task(self,fn,args):
        return threading.Thread(target=fn,args=args,daemon=True)

    def select_model(self,key,choice):
        try:
            state=self.state
            if profile(state.chat_model)!=choice:
                candidate=profiles.ready_model(profiles.cached(choice),choice)
                state.chat.switch(candidate)
                state.chat_model=candidate
            reply=dict(ok=True)
        except ValueError as exc:reply=dict(error=str(exc))
        except OSError:reply=dict(error='无法读取主机模型文件')
        finally:self.select_lock.release()
        with contextlib.suppress(OSError):self.wire.send(key,'result',reply)

    def manage_model(self,key,op,value):
        if self.port!='org.agentos.chat':
            return self.wire.send(key,'result',dict(error='共享对话由机主选择模型'))
        if op=='getChat':
            if not isinstance(value,str) or value not in profiles.BY_KEY:raise ValueError
            if not (catalog.STORE/value/'chat.gguf').is_file():
                if not catalog.guard.acquire(False):
                    return self.wire.send(key,'result',dict(error='已有下载任务'))
                catalog.status[value]='正在连接'
                self.task(catalog.install,(value,)).start()
            return self.wire.send(key,'result',dict(ok=True))
        if not isinstance(value,str) or value not in profiles.CHOICES:raise ValueError
        if not self.select_lock.acquire(False):
            return self.wire.send(key,'result',dict(error='正在切换模型，请稍候'))
        self.task(self.select_model,(key,profiles.CHOICES[value])).start()

    def receive(self,key,op,value):
        try:
            if op in ('getChat','selectChat'):return self.manage_model(key,op,value)
            if op=='state':return self.wire.send(key,'result',self.report())
            if op=='sleep':
                report=self.report()
                result='busy' if report['inUse'] else 'sleeping' if report['chat'].get('sleeping') else 'requested' if self.state.chat.sleep_if_idle() else 'busy'
                return self.wire.send(key,'result',result)
            if op=='idle' and type(value)==int and value in (0,1,5,15,30):
                self.state.idle_seconds=value*60
                return self.wire.send(key,'result',True)
            if op=='mode' and value in ['cpu','auto',*self.state.engines]:
                self.state.compute_mode=value
                return self.wire.send(key,'result',True)
            if op=='probe':
                if not self.probe.acquire(False):raise ValueError
                self.task(self.check,(key,)).start()
                return
            with self.lock:
                if op=='reset':
                    for job in self.jobs.values():job[2].set()
                    self.jobs.clear()
                    return
                if op=='cancel':
                    job=self.jobs.pop(key,None)
                    if job:job[2].set()
                    return
                if op in ROUTES:
                    if key in self.jobs or len(self.jobs)>=STREAMS:raise ValueError
                    self.jobs[key]=[op,bytearray(),threading.Event()]
                    return
                job=self.jobs.get(key)
                if not job or len(job)!=3:raise ValueError
                route,body,cancel=job
                if op=='part':
                    part=decode(value)
                    if route!='chat' or len(body)+len(part)>LIMIT:raise ValueError
                    body.extend(part)
                    return
                if op!='go':raise ValueError
                worker=self.task(self.respond,(key,route,body,cancel))
                job.append(worker)
                worker.start()
        except (ValueError,OSError):
            with self.lock:
                job=self.jobs.pop(key,None)
                if job:job[2].set()
            self.wire.send(key,'error')

    def check(self,key):
        import accelerator
        try:
            result=accelerator.check_gpu(self.state.compute_mode,profile(getattr(self.state,'chat_model',None)).key)
            self.wire.send(key,'result',dict(result,host=True))
        except (OSError,ValueError):
            with contextlib.suppress(OSError):self.wire.send(key,'error')
        finally:self.probe.release()

    def respond(self,key,route,body,cancel):
        try:
            if cancel.is_set():return
            with socket.socket(socket.AF_UNIX) as engine:
                engine.settimeout(15)
                engine.connect(str(quickchat.endpoint(self.state.runtime)))
                header=(ROUTES[route]+b' HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n'
                        b'Content-Type: application/json\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n')
                engine.sendall(header+body)
                while not cancel.is_set() and not self.wire.stop.is_set():
                    if not select.select([engine],[],[],.25)[0]:continue
                    chunk=engine.recv(CHUNK)
                    if not chunk:
                        self.wire.send(key,'end')
                        break
                    self.wire.send(key,'data',encode(chunk))
        except OSError:
            with contextlib.suppress(OSError):self.wire.send(key,'error')
        finally:
            with self.lock:
                if key in self.jobs and self.jobs[key][2] is cancel:self.jobs.pop(key)


class SharedHost(Host):
    """Only acknowledge a new login after all previous writers and model processes stop."""
    port='org.agentos.chat.shared'

    def __init__(self,state,model):
        self.model=model
        self.mode=state.compute_mode
        self.idle=state.idle_seconds
        self.running=set()
        self.tracking=threading.Lock()
        self.active=False
        super().__init__(state)

    def task(self,fn,args):
        def work():
            try:fn(*args)
            finally:
                with self.tracking:self.running.discard(threading.current_thread())
        thread=threading.Thread(target=work,daemon=True)
        with self.tracking:self.running.add(thread)
        return thread

    def release(self):
        import accelerator
        self.active=False
        with self.lock:
            for job in self.jobs.values():job[2].set()
            self.jobs.clear()
        service=self.state.chat
        self.state.chat=None
        accelerator.stop(service)
        self.state.compute=None
        self.state.compute_mode=self.mode
        self.state.idle_seconds=self.idle
        with self.tracking:workers=list(self.running)
        for worker in workers:worker.join(timeout=4)
        with self.tracking:return not self.running

    def receive(self,key,op,value):
        if op not in ('enter','leave'):
            if self.active:super().receive(key,op,value)
            return
        import accelerator
        if not self.release() or self.state.abort.is_set():
            return self.wire.send(key,'error')
        if op=='enter':
            plan,reason=accelerator.choose(self.mode,profile(self.model).key)
            if not quickchat.start(self.state,self.model,plan,self.mode,reason):
                return self.wire.send(key,'error')
            self.active=True
            print('AgentOS | fresh engine',self.state.chat.pid,flush=True)
        else:print('AgentOS | model session cleared',flush=True)
        self.wire.send(key,'result',True)
