"""One stable endpoint per account while model engines warm up and switch.
Only the explicitly opted-in personal VM launcher uses TCP.
"""
from contextlib import contextmanager
import fcntl
import http.client
import json
import os
import stat
import struct
import asyncio
from pathlib import Path
import socket
import subprocess as sp
import tempfile
import threading
import time

import accelerator as gpu
import network
from profiles import LARGE,profile,memory

GRACE=2.5
NATIVE_LIMIT=35
NATIVE_GRACE=7
PREPARE_LIMIT=260
CPU_LIMIT=72
STANDBY_BYTES=2048*1024*1024

def endpoint(runtime):
    directory=Path(runtime)
    info=directory.lstat()
    if not directory.is_absolute() or not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.geteuid() or info.st_mode&0o077:
        raise PermissionError('缺少账户专用的运行目录')
    return directory/'agentos-chat.sock'

@contextmanager
def listener(session):
    if getattr(session,'personal',False) is True:
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            sock.bind(('127.0.0.1',17418))
            yield sock
        return
    path=endpoint(session.runtime)
    lock=os.open(path.with_suffix('.lock'),os.O_CREAT|os.O_NOFOLLOW|os.O_RDWR|os.O_NONBLOCK,0o600)
    try:
        if not stat.S_ISREG(os.fstat(lock).st_mode):raise ValueError('模型服务锁异常')
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if os.path.lexists(path):
            info=path.lstat()
            if not stat.S_ISSOCK(info.st_mode) or info.st_uid!=os.geteuid():
                raise ValueError('账户模型地址被占用')
            with socket.socket(socket.AF_UNIX) as check:
                check.settimeout(.5)
                try:check.connect(str(path))
                except ConnectionRefusedError:path.unlink()
                else:raise ValueError('账户模型已运行')
        with socket.socket(socket.AF_UNIX) as sock:
            sock.bind(str(path))
            inode=path.lstat().st_ino
            try:
                path.chmod(0o600)
                yield sock
            finally:
                if os.path.lexists(path) and path.lstat().st_ino==inode:path.unlink()
    finally:os.close(lock)

class LocalHTTP(http.client.HTTPConnection):
    def connect(self):
        self.sock=socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(endpoint(Path(os.environ['XDG_RUNTIME_DIR']))))
        peer=self.sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12)
        if struct.unpack('iII',peer)[1]!=os.geteuid():raise PermissionError('本机模型不属于当前账户')

def query(route,payload=None,timeout=25,limit=1048576):
    client=LocalHTTP('localhost',timeout=timeout)
    try:
        body=json.dumps(payload).encode() if payload is not None else None
        client.request('POST' if body else 'GET',route,body,{'Content-Type':'application/json','Connection':'close'})
        with client.getresponse() as resp:
            if resp.status!=200:raise OSError('本机模型暂不可用')
            data=resp.read(limit+1)
            if len(data)>limit:raise ValueError('本机模型响应过长')
            return json.loads(data)
    except http.client.HTTPException as e:raise OSError('本机模型响应中断') from e
    finally:client.close()

def room():
    # Budget for a second copy of the pinned small model, KV and the desktop.
    try:
        mem=Path('/proc/meminfo').read_text().split('MemAvailable:')[1]
        free=int(mem.split()[0])*1024
        cgroup=Path('/sys/fs/cgroup')
        if (cgroup/'memory.max').is_file():
            cap=(cgroup/'memory.max').read_text().strip()
            if cap!='max':
                free=min(free,int(cap)-int((cgroup/'memory.current').read_text()))
        return free>=STANDBY_BYTES
    except (IndexError,ValueError,OSError):return False

# Use only synthetic input on a newly created Vulkan engine. A short
# completion alone does not exercise long-prompt compute pipelines.
VULKAN_PROMPT = ('A calm morning by the lake. ' * 178) + 'Answer with the number only. What is one plus one?'

async def ping(path,generate=False,*,long_prompt=False):
    reader,writer=await asyncio.open_unix_connection(path)
    try:
        data=b'{"model":"qwen","messages":[{"role":"user","content":"1+1"}],"max_tokens":2,"temperature":0}' if generate else b''
        if long_prompt:
            if not generate:raise ValueError('missing completion')
            data=json.dumps(dict(model='qwen',messages=[dict(role='user',content=VULKAN_PROMPT)],
                                 max_tokens=2,temperature=0,cache_prompt=False)).encode()
        route=b'POST /v1/chat/completions' if generate else b'GET /health'
        writer.write(route+b' HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nContent-Type: application/json\r\nContent-Length: '+str(len(data)).encode()+b'\r\n\r\n'+data)
        await writer.drain()
        head=await reader.readuntil(b'\r\n\r\n')
        if head.split(b' ',2)[1]!=b'200':return False
        body=bytearray()
        while len(body)<65536:
            part=await reader.read(8192)
            if not part:break
            body.extend(part)
        if long_prompt:
            try:
                answer=json.loads(body)
                usage=answer['usage']
                return (1024<=usage['prompt_tokens']<=2048 and usage['completion_tokens']>0
                        and bool(answer['choices'][0]['message']['content']))
            except (KeyError,TypeError,ValueError,IndexError):return False
        return (b'"choices"' if generate else b'"ok"') in body
    finally:writer.close()

async def pipe(reader,writer):
    while True:
        data=await reader.read(65536)
        if not data:
            writer.write_eof()
            return
        writer.write(data)
        await writer.drain()

class Engine:
    def __init__(self,model,path,plan):
        self.path,self.plan,self.active=path,plan,0
        self.ev=gpu.Evidence()
        self.layers=profile(model).layers
        args=gpu.command(plan,model,str(path))
        self.proc=sp.Popen(args,env=plan.env(),cwd=network.ROOT/'lib',stdout=sp.DEVNULL,stderr=sp.PIPE)
        self.ev.follow(self.proc)

    async def prepare(self):
        while self.proc.poll() is None:
            try:
                if await asyncio.wait_for(ping(self.path),1):
                    if not self.plan.path:return True
                    # A health response alone precedes JIT of the prompt kernels.
                    if not await ping(self.path,True) or self.ev.layers!=(self.layers,self.layers):return False
                    if self.plan.api=='vulkan':
                        return await ping(self.path,True,long_prompt=True)
                    return True
            except (OSError,asyncio.IncompleteReadError,asyncio.TimeoutError):pass
            await asyncio.sleep(.12)
        return False

class AutoChat:
    managed_chat=True
    def __init__(self,session,model,plan,mode,reason):
        self.mode=mode
        self.release=threading.Event()
        self.server=None
        self.parallel=plan.api in ('cuda','vulkan') and mode=='auto'
        self.reason=reason
        self.session=session
        self.model=model
        self.profile=profile(model)
        self.change=None
        self.rollback=None
        self.plan=plan
        self.engines=[]
        self.current=None
        self.count=0
        self.usable=threading.Event()
        self.ended=threading.Event()
        self.closing=threading.Event()
        self.thread=threading.Thread(target=self.run,daemon=True,name='agentos-auto-chat')

    @property
    def pid(self):return self.current.proc.pid if self.current else None
    def poll(self):
        # The relay, not a replaceable subprocess, owns the endpoint.
        return 1 if self.ended.is_set() else None

    def close(self):
        self.closing.set()
        self.thread.join()

    def run(self):
        try:
            with tempfile.TemporaryDirectory(prefix='agentos-') as folder:
                self.folder=Path(folder)
                asyncio.run(self.serve())
        except (OSError,ValueError,RuntimeError):pass
        finally:
            for engine in self.engines:gpu.stop(engine.proc)
            self.ended.set()
            self.usable.set()

    def sleep_if_idle(self):
        if self.count or not self.current or self.session.compute.get('preparing'):return False
        self.release.set()
        return True

    def stopping(self):
        return self.closing.is_set() or self.session.abort.is_set()

    async def handle(self,reader,writer):
        if self.count>=16:
            writer.close()
            return
        self.count+=1
        engine=None
        try:
            # Do not power up an engine for a bare connect or a port probe.
            head=await asyncio.wait_for(reader.read(65536),20)
            if not head:return
            self.release.clear()
            while not self.current or self.current.proc.poll() is not None:
                # Wait only before dispatch. Never replay a partially sent request.
                self.available.clear()
                self.pending.set()
                await self.available.wait()
            if self.stopping():return
            engine=self.current
            engine.active+=1
            src,dst=await asyncio.open_unix_connection(engine.path)
            try:
                dst.write(head)
                await dst.drain()
                up=asyncio.create_task(pipe(reader,dst))
                try:await pipe(src,writer)
                finally:
                    up.cancel()
                    await asyncio.gather(up,return_exceptions=True)
            finally:dst.close()
        except (OSError,RuntimeError,asyncio.TimeoutError):pass
        finally:
            if engine:
                engine.active-=1
                self.last=time.monotonic()
            self.count-=1
            writer.close()

    async def boot(self,plan):
        engine=None
        try:
            name=plan.api+('-native' if plan.module else '')
            engine=Engine(self.model,self.folder/(name+'-'+str(len(self.engines))+'.sock'),plan)
            self.engines.append(engine)
            limit=NATIVE_LIMIT if plan.module else PREPARE_LIMIT if plan.path else CPU_LIMIT
            if await asyncio.wait_for(engine.prepare(),limit):
                if engine.proc.poll() is None:return engine
        except (OSError,ValueError,IndexError,asyncio.TimeoutError,asyncio.IncompleteReadError):pass
        if engine:gpu.stop(engine.proc)
        return None

    async def prepare_primary(self):
        for plan in self.plan.attempts():
            if self.closing.is_set() or self.session.abort.is_set():return None
            if not plan.path and self.plan.path:break
            engine=await self.boot(plan)
            if engine:return engine
            if plan.module:self.reason='已使用通用 CUDA'
        return None

    async def cycle(self,sock):
        start=time.monotonic()
        grace=NATIVE_GRACE if self.plan.module else GRACE
        primary=asyncio.create_task(self.prepare_primary())
        cpu=None
        lost_gpu=False
        try:
            while not self.stopping():
                if self.change and not self.rollback:return 'switch'
                preferred=primary.result() if primary.done() and not lost_gpu else None
                if preferred and preferred.proc.poll() is not None:
                    if not preferred.plan.path:return 'retry-cpu'
                    # Keep any live CPU serving earlier requests during GPU loss.
                    lost_gpu=True
                    preferred=None
                    self.recovering()
                if self.plan.path and not cpu and not preferred and (primary.done() or (self.parallel and time.monotonic()-start>=grace and room() and (not self.profile.ram or memory()>=self.profile.ram+1024))):
                    cpu=asyncio.create_task(self.boot(gpu.Plan()))
                fallback=cpu.result() if cpu and cpu.done() else None
                if fallback and fallback.proc.poll() is not None:
                    if not preferred:return 'retry-cpu'
                    fallback=cpu=None
                selected=preferred or fallback
                if selected and selected.proc.poll() is None:
                    if self.current is not selected or (not preferred and primary.done() and self.session.compute.get('preparing')):
                        name='Vulkan' if self.plan.api=='vulkan' else 'CUDA'
                        reason=self.reason if preferred else ('GPU 未能就绪，已改用 CPU' if primary.done() else f'正在准备 {name}，就绪后用于新请求')
                        if lost_gpu:reason='显卡推理进程已退出，已切换 CPU。休眠后唤醒将重新检测。'
                        report=selected.ev.status(selected.plan,reason)
                        report.update(preparing=not primary.done(),sleeping=False,waking=False)
                        if report['preparing']:report['warmingBackend']=self.plan.api
                        self.current=selected
                        self.session.compute=report
                        self.last=time.monotonic()
                        if not self.server:
                            listen=asyncio.start_unix_server if sock.family==socket.AF_UNIX else asyncio.start_server
                            self.server=await listen(self.handle,sock=sock,backlog=16)
                        if self.change:
                            self.change[1].set_result(None)
                            self.change=self.rollback=None
                        self.available.set()
                        self.usable.set()
                    if preferred and fallback and not fallback.active:
                        gpu.stop(fallback.proc)
                        cpu=None
                    timeout=getattr(self.session,'idle_seconds',300)
                    expired=timeout>0 and time.monotonic()-self.last>=timeout
                    if primary.done() and not self.count and (self.release.is_set() or expired):
                        self.current=None
                        self.available.clear()
                        self.pending.clear()
                        self.release.clear()
                        return 'sleep'
                elif selected:
                    continue
                elif primary.done() and (not self.plan.path or (cpu and cpu.done())):break
                await asyncio.sleep(.08)
        finally:
            tasks=[t for t in (primary,cpu) if t]
            for task in tasks:task.cancel()
            await asyncio.gather(*tasks,return_exceptions=True)
        return False

    def recovering(self):
        self.current=None
        self.available.clear()
        self.release.clear()
        self.session.compute=dict(backend=None,layers=None,device=None,native=False,
                                  preparing=False,reason='正在恢复本机对话',sleeping=False,waking=True)

    def switch(self,model):
        """Reserve a quiet instant on the same loop that accepts requests."""
        async def request():
            if self.stopping() or self.change or self.count or self.session.compute.get('preparing'):
                raise ValueError('模型正在使用，请等回答结束后再切换')
            if self.model==model:return
            if not self.current and not self.session.compute.get('sleeping'):
                raise ValueError('模型正在恢复，请稍后重试')
            result=asyncio.get_running_loop().create_future()
            self.change=(model,result)
            self.current=None
            self.available.clear()
            self.pending.set()
            await result
        import concurrent.futures
        if self.stopping() or self.poll() is not None:raise ValueError('对话服务已关闭')
        task=request()
        try:future=asyncio.run_coroutine_threadsafe(task,self.loop)
        except RuntimeError:
            task.close()
            raise ValueError('对话服务已退出') from None
        while not self.ended.is_set():
            try:return future.result(.25)
            except concurrent.futures.TimeoutError:continue
            except concurrent.futures.CancelledError:break
        raise ValueError('对话服务已退出')

    async def serve(self):
        self.loop=asyncio.get_running_loop()
        self.available=asyncio.Event()
        self.pending=asyncio.Event()
        with listener(self.session) as sock:
            try:
                retried=False
                while not self.stopping():
                    outcome=await self.cycle(sock)
                    if self.stopping():break
                    if not outcome and self.change and self.rollback:
                        self.change[1].set_exception(ValueError('新模型启动失败，正在恢复原模型'))
                        self.model,self.profile=self.rollback
                        self.change=self.rollback=None
                        self.pending.set()
                        outcome='restore'
                    if not outcome:break
                    if outcome=='retry-cpu':
                        # Bound restarts. Persistent faults must not spin under memory pressure.
                        if retried or not self.server:break
                        self.recovering()
                        retried=True
                    # The relay owns the stable endpoint. Drop the whole inference
                    # process, including its CUDA context, before reporting sleep.
                    for engine in self.engines:
                        gpu.stop(engine.proc)
                        engine.path.unlink(missing_ok=True)
                    self.engines.clear()
                    if outcome=='retry-cpu':
                        self.plan,self.reason=gpu.Plan(),'本机推理进程已恢复，使用 CPU'
                        self.parallel=False
                        continue
                    retried=False
                    self.session.compute=dict(backend=None,layers=None,device=None,native=False,
                                              preparing=False,reason='',sleeping=not self.pending.is_set(),waking=self.pending.is_set())
                    while not self.pending.is_set() and not self.stopping():
                        await asyncio.sleep(.12)
                    if self.stopping():break
                    if self.change:
                        self.rollback=(self.model,self.profile)
                        self.model=self.change[0]
                        self.profile=profile(self.model)
                    self.session.compute=dict(self.session.compute,sleeping=False,waking=True)
                    # Another account may now be using the device.
                    self.mode=getattr(self.session,'compute_mode',self.mode)
                    self.plan,self.reason=await asyncio.to_thread(gpu.choose,self.mode,self.profile.key)
                    self.parallel=self.plan.api in ('cuda','vulkan') and self.mode=='auto'
            finally:
                if self.server:
                    self.server.close()
                    await self.server.wait_closed()

def start(session,model,plan,mode='auto',reason=''):
    worker=AutoChat(session,model,plan,mode,reason)
    worker.thread.start()
    if worker.usable.wait(NATIVE_LIMIT+PREPARE_LIMIT+CPU_LIMIT+10) and not session.abort.is_set() and worker.poll() is None:
        session.chat=worker
        return True
    worker.close()
    return False
