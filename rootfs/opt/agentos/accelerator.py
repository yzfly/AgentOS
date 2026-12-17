"""Optional llama.cpp b13171 backends. Installed per user, never in the shared model store."""
import hashlib,json,os,re,shutil,socket,subprocess as sp,tarfile,tempfile,threading,time,urllib.request
from dataclasses import dataclass,replace
from pathlib import Path
import network

VERSION='b13171'
LOADER='ld-linux-x86-64.so.2'
DEBIAN='https://deb.debian.org/debian/pool/main/'
UPSTREAM='https://github.com/ggml-org/llama.cpp/releases/download/'+VERSION+'/'
# Exact archive digest and exact output targets. No tar paths or links are extracted.
ABI=[
 (DEBIAN+'g/glibc/libc6_2.41-12+deb13u5_amd64.deb','b59b0625cd1a791375d40dab23a4d5d3d0641e3d0a773501becdc3725b7f99cf',
  [LOADER,'libc.so.6','libdl.so.2','libm.so.6','libpthread.so.0','librt.so.1']),
 (DEBIAN+'g/gcc-14/libstdc++6_14.2.0-19_amd64.deb','ab1fa05837aa7a92aae748fd07a18a35f7d18bb4a71c4724fe2bbf0e32089de0',['libstdc++.so.6.0.33']),
 (DEBIAN+'g/gcc-14/libgcc-s1_14.2.0-19_amd64.deb','3c71917b490d1a17aed43196a2787a256ecf060526cdb20216a74bedc061b150',['libgcc_s.so.1'])]
ASSETS={
 'cuda':[
 (UPSTREAM+'llama-b13171-bin-ubuntu-cuda-12.8-x64.tar.gz','cf3216ad10c759152cefae78fd99ed06c3463a0fbe0ca90d03acf237cf666742',['libggml-cuda.so']),
 (UPSTREAM+'cudart-llama-b13171-bin-ubuntu-cuda-12.8-x64.tar.gz','ae71fc04fd352174d58f64280ffec8fef0b082e78abab54cf32b711581878699',['libcublasLt.so.12','libcublas.so.12','libcudart.so.12'])],
 'vulkan':[(UPSTREAM+'llama-b13171-bin-ubuntu-vulkan-x64.tar.gz','40233e459624654c2d05cc4e43df51c3072be4ac255e3d83e69380fe1a2708b0',['libggml-vulkan.so'])]}
def folder():
    return Path.home()/'.local/share/agentos'/VERSION

def name(item):
    return 'libstdc++.so.6' if item=='libstdc++.so.6.0.33' else item

def headless_icd():
    # Some NVIDIA containers expose EGL and the device but omit the Vulkan manifest.
    if os.environ.get('VK_DRIVER_FILES') or os.environ.get('VK_ICD_FILENAMES'):return
    for directory in ('/usr/share/vulkan/icd.d','/etc/vulkan/icd.d','/usr/local/share/vulkan/icd.d'):
        if any(Path(directory).glob('*.json')):return
    for directory in (network.ROOT/'driver',Path('/usr/lib64-nvidia'),Path('/usr/local/nvidia/lib64'),Path('/usr/lib/x86_64-linux-gnu')):
        lib=directory/'libEGL_nvidia.so.0'
        if lib.is_file():return lib

def hardware_icds():
    # These private glibc drivers must never be loaded by the musl compositor.
    directory=network.ROOT/'backends'/VERSION/'vulkan/icd'
    if not directory.is_dir():return None
    import gpu_devices
    return gpu_devices.manifests(directory)

def icd_environment(env):
    bundled=hardware_icds()
    if bundled is not None:
        selected=os.pathsep.join(map(str,bundled)) or '/dev/null'
        env.update(VK_ICD_FILENAMES=selected,VK_DRIVER_FILES=selected)
        return env
    driver=headless_icd()
    if driver:
        directory=Path.home()/'.cache/agentos'
        directory.mkdir(mode=0o700,parents=True,exist_ok=True)
        dest=directory/'nvidia-vulkan.json'
        data=json.dumps(dict(file_format_version='1.0.0',ICD=dict(library_path=str(driver),api_version='1.3.0')))
        with tempfile.NamedTemporaryFile(dir=directory,mode='w',delete=False) as tmp:
            tmp.write(data)
        os.replace(tmp.name,dest)
        env.update(VK_ICD_FILENAMES=str(dest),VK_DRIVER_FILES=str(dest))
    return env

def vulkan_driver():
    bundled=hardware_icds()
    if bundled is not None:return bool(bundled)
    # A render node alone (e.g. a virtio display) does not supply a Vulkan ICD.
    override=os.environ.get('VK_DRIVER_FILES') or os.environ.get('VK_ICD_FILENAMES')
    if override:return any(Path(f).is_file() for f in override.split(os.pathsep) if f)
    if headless_icd():return True
    folders=[Path(p) for p in ('/etc','/usr/share','/usr/local/share','/usr/local/etc')]
    folders.extend([Path(os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config'),
                    Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')])
    for base in folders:
        for manifest in (base/'vulkan/icd.d').glob('*.json'):
            try:
                if not manifest.is_file() or manifest.stat().st_size>65536:continue
                lib=json.loads(manifest.read_bytes())['ICD']['library_path']
                if not isinstance(lib,str) or not lib:continue
                if re.search('lvp_icd|libvulkan_lvp|swiftshader|lavapipe',lib,re.I):continue
                if '/' not in lib or (manifest.parent/lib).is_file():return True
            except (OSError,ValueError,KeyError,TypeError,RecursionError):continue
    return False

def candidates():
    if os.uname().machine!='x86_64' or not (network.ROOT/'lib'/LOADER).is_file():return []
    def access(pattern):
        return any(p.is_char_device() and os.access(p,os.R_OK|os.W_OK) for p in Path('/dev').glob(pattern))
    apis=[]
    if access('nvidia[0-9]*') and access('nvidiactl'):apis.append('cuda')
    if (access('dri/renderD*') or 'cuda' in apis) and vulkan_driver():
        apis.append('vulkan')
    return apis

def backend(api):
    for base in (network.ROOT/'backends'/VERSION,folder()):
        path=base/api
        if (path/'.ready').is_file() and all((path/name(f)).is_file() for _,_,files in ABI+ASSETS[api] for f in files):
            return path

def unpack(file,asset,dest):
    url,digest,files=asset
    sums=hashlib.sha256()
    with file.open('rb') as f:
        while chunk:=f.read(1024*1024):sums.update(chunk)
        if sums.hexdigest()!=digest:raise ValueError('加速组件校验失败')
        f.seek(0)
        if url.endswith('.deb'):
            if f.read(8)!=b'!<arch>\n':raise ValueError('运行库格式异常')
            while header:=f.read(60):
                if header[:16].strip().rstrip(b'/')==b'data.tar.xz':break
                size=int(header[48:58])
                f.seek(size+size%2,1)
            else:raise ValueError('缺少运行库')
        left=set(files)
        with tarfile.open(fileobj=f,mode='r|*') as arc:
            for m in arc:
                part=Path(m.name).name
                if part not in left or not m.isfile():continue
                target=dest/name(part)
                with arc.extractfile(m) as source,target.open('xb') as sink:shutil.copyfileobj(source,sink,1024*1024)
                target.chmod(0o755 if part==LOADER else 0o644)
                left.remove(part)
                if not left:break
        if left:raise ValueError('加速组件不完整')

def install(api,base,fetch):
    base.mkdir(mode=0o700,parents=True,exist_ok=True)
    if shutil.disk_usage(base).free<(1900 if api=='cuda' else 165)*1024**2:raise ValueError('请先释放磁盘空间')
    with tempfile.TemporaryDirectory(dir=base,prefix='.prepare-') as tmp:
        out=Path(tmp)/'lib'
        out.mkdir()
        archive=Path(tmp)/'payload'
        for asset in ABI+ASSETS[api]:
            fetch(asset[0],archive)
            unpack(archive,asset,out)
            archive.unlink()
        # libggml locates the CPU plugins next to the active dynamic loader.
        for f in (network.ROOT/'lib').glob('libggml-cpu-*.so'):
            (out/f.name).symlink_to(f.absolute())
        (out/'.ready').touch()
        out.rename(base/api)

class Downloads:
    def __init__(self,abort):
        self.abort=abort
        self.lock=threading.Lock()
        self.progress={}
    def state(self):
        return {k:'已安装' if backend(k) else self.progress.get(k,'未安装') for k in candidates()}
    def start(self,api):
        if api not in candidates():raise ValueError('未检测到可访问的显卡，请检查驱动和权限')
        if backend(api):return '已安装'
        if not self.lock.acquire(False):raise ValueError('正在准备另一项加速组件')
        self.progress[api]='正在连接'
        def run():
            total=0
            def download(url,path):
                nonlocal total
                with urllib.request.urlopen(url,timeout=60) as response,path.open('xb') as out:
                    if not response.url.startswith('https://'):raise ValueError('请检查下载来源')
                    while chunk:=response.read(512*1024):
                        if self.abort.is_set():raise InterruptedError()
                        total+=len(chunk)
                        if total>(838 if api=='cuda' else 46)*1000000:raise ValueError('下载大小异常')
                        out.write(chunk)
                        self.progress[api]='正在下载 '+str(total//1000000)+' MB'
                self.progress[api]='正在校验'
            try:install(api,folder(),download)
            except ValueError as e:self.progress[api]='失败 · '+str(e)[:70]
            except Exception:self.progress[api]='失败 · 请检查网络和磁盘后重试'
            finally:self.lock.release()
        threading.Thread(target=run,daemon=True).start()
        return '正在准备'


@dataclass(frozen=True)
class Plan:
    api:str='cpu'
    device:str='none'
    label:str='CPU'
    free:int=0
    path:Path|None=None
    module:Path|None=None
    loader:Path|None=None

    def attempts(self):
        yield self
        if self.module:yield replace(self,module=None,loader=None)
        if self.path:yield Plan()

    def command(self,binary,*args):
        cmd=network.native(binary,*args)
        if self.path:
            root=network.ROOT
            dirs=[self.path,root/'lib',root/'driver','/usr/lib64-nvidia','/usr/local/nvidia/lib64',
                  '/usr/lib/x86_64-linux-gnu','/usr/lib64','/usr/lib']
            cmd=[str(self.loader or self.path/LOADER),'--library-path',':'.join(map(str,dirs)),str(root/binary),*args]
        return cmd
    def options(self):
        return ['--device',self.device,'-ngl','99','-sm','none','-fit','off'] if self.path else ['--device','none','-ngl','0']
    def env(self):
        env={k:v for k,v in os.environ.items() if not k.startswith(('LLAMA_ARG_','GGML_','LD_'))}
        if self.path:env['GGML_BACKEND_PATH']=str(self.module or self.path/('libggml-'+self.api+'.so'))
        return icd_environment(env) if self.api=='vulkan' else env

NATIVE=Path(__file__).resolve().parent/'native'/VERSION

def optimized(plan,listing):
    """Use a matching native module only for a homogeneous CUDA device list."""
    if plan.api!='cuda':return plan
    # A mixed host can use multiple visible cards during backend initialization.
    cards=re.findall(r'^\s*CUDA(\d+): (.+?) \(\d+ MiB, \d+ MiB free\)\s*$',listing,re.M)
    reports=re.findall(r'\bDevice (\d+): (.+?), compute capability (\d+\.\d+),',listing)
    if not cards or len(cards)!=len(reports):return plan
    if any(cap!='7.5' for _,_,cap in reports):return plan
    if sorted(cards)!=sorted((index,name) for index,name,_ in reports):return plan
    if (plan.device.removeprefix('CUDA'),plan.label) not in cards:return plan
    folder=NATIVE/'sm75'
    path=folder/'libggml-cuda.so'
    stamp=folder/'sha256'
    try:
        if not path.is_file() or path.is_symlink() or stamp.is_symlink() or not stamp.is_file():return plan
        if path.stat().st_size>256*1024**2 or stamp.stat().st_size>128:return plan
        expected=stamp.read_text(encoding='ascii').strip()
        if not re.fullmatch('[a-f0-9]{64}',expected):return plan
        digest=hashlib.sha256()
        with path.open('rb') as lib:
            while chunk:=lib.read(1024*1024):digest.update(chunk)
        if digest.hexdigest()!=expected:return plan
        # ggml also auto-discovers plugins next to /proc/self/exe. The normal loader
        # lives alongside the generic CUDA backend, which would otherwise win.
        source=plan.path/LOADER
        if source.stat().st_size>1024*1024:return plan
        binary=source.read_bytes()
        cache=Path.home()/'.cache/agentos'/VERSION/'loader'
        cache.mkdir(mode=0o700,parents=True,exist_ok=True)
        meta=cache.lstat()
        if cache.is_symlink() or meta.st_uid!=os.geteuid() or meta.st_mode&0o077:return plan
        if any(cache.glob('libggml-*.so*')):return plan
        loader=cache/hashlib.sha256(binary).hexdigest()
        if not (loader.is_file() and not loader.is_symlink() and loader.stat().st_size==len(binary) and
                os.access(loader,os.X_OK) and loader.read_bytes()==binary):
            with tempfile.NamedTemporaryFile(dir=cache,delete=False) as tmp:
                temp=Path(tmp.name)
                try:
                    tmp.write(binary)
                    tmp.flush()
                    os.fchmod(tmp.fileno(),0o700)
                    tmp.close()
                    os.replace(temp,loader)
                finally:temp.unlink(missing_ok=True)
        if not os.access(loader,os.X_OK):return plan
    except (OSError,ValueError):return plan
    return replace(plan,module=path,loader=loader)

def parse(api,path,listing):
    for line in listing.splitlines():
        m=re.fullmatch(r'\s*((?:CUDA|Vulkan)\d+): (.{1,140}) \((\d+) MiB, (\d+) MiB free\)\s*',line)
        if not m or not m[1].lower().startswith(api) or not m[2].isprintable():continue
        if re.search('llvmpipe|lavapipe|swiftshader|software rasterizer',m[2],re.I):continue
        if 0<=int(m[4])<=int(m[3]):
            yield Plan(api,m[1],m[2],int(m[4]),path)

def budget(kind):
    from profiles import BY_KEY
    return BY_KEY[kind].minimum if kind in BY_KEY else 2048

def check_gpu(mode,kind='chat'):
    """Snapshot the next chat placement without loading weights or changing preferences."""
    target=mode if mode in ('cuda','vulkan') else 'auto'
    checks={}
    plan,reason=choose(target,kind,checks=checks)
    if not checks:
        if os.uname().machine!='x86_64' or not (network.ROOT/'lib'/LOADER).is_file():
            reason='当前系统缺少 GPU 推理运行库'
        elif target!='auto' and candidates():
            reason='所选接口不可用，请尝试自动模式'
        elif any(Path('/dev/dri').glob('renderD*')) and not vulkan_driver() and target!='cuda':
            reason='未找到 Vulkan 硬件驱动，本机对话将使用 CPU'
        elif any(Path('/dev').glob('nvidia[0-9]*')) or any(Path('/dev/dri').glob('renderD*')):
            reason='无法访问显卡，请检查驱动和当前账户权限'
        else:
            reason='系统没有可用的 GPU 接口，请检查驱动或虚拟机设备'
    return dict(mode=mode,backend=plan.api,device=plan.label,availableMiB=plan.free if plan.path else None,
                minimumMiB=budget(kind),checks=checks,reason=reason)

def choose(mode,kind='chat',checks=None):
    if mode=='cpu':return Plan(),''
    found=[]
    reason='未检测到可访问的 GPU'
    for api in candidates():
        if mode not in ('auto',api):continue
        path=backend(api)
        if checks is not None:checks[api]='missing' if not path else 'failed'
        if not path:
            reason='请在模型设置中下载加速组件'
            continue
        probe=Plan(api,path=path)
        try:
            proc=sp.run(probe.command('llama-server','--verbosity','5','--list-devices'),env=probe.env(),cwd=network.ROOT/'lib',
                        capture_output=True,text=True,errors='replace',timeout=12,check=True)
            listing=proc.stdout+'\n'+proc.stderr
            devices=list(parse(api,path,listing))
            if checks is not None:checks[api]='memory' if devices else 'no-device'
            found.extend(devices)
        except (OSError,sp.SubprocessError):pass
        reason='GPU 初始化失败，请检查驱动和访问权限'
        # Leave headroom for the desktop and KV cache for the selected profile.
        minimum=budget(kind)
        # Vulkan can overstate the same NVIDIA card's remaining budget.
        # Do not retry it through a second API when CUDA already found low VRAM.
        low={d.label for d in found if d.api=='cuda' and d.free<minimum}
        valid=[d for d in found if d.free>=minimum and not (d.api=='vulkan' and d.label in low)]
        if valid:
            best=max(valid,key=lambda d:d.free)
            if checks is not None:
                checks[api]='ready'
                return best,''
            return optimized(best,listing),''
    if found:reason='可用显存不足，已保留桌面运行空间'
    elif checks and 'missing' in checks.values():reason='请下载对应的加速组件，再检测显卡'
    return Plan(),reason

class Evidence:
    def __init__(self):
        self.layers=None
        self.oom=False
    def drain(self,pipe):
        # Never retain generated text, request bodies or driver diagnostics.
        with pipe:
            for raw in pipe:
                m=re.search(rb'offloaded (\d+)/(\d+) layers to GPU',raw)
                if m and int(m[1])>0:self.layers=(int(m[1]),int(m[2]))
                if b'out of memory' in raw.lower():self.oom=True
    def follow(self,process):
        thread=threading.Thread(target=self.drain,args=(process.stderr,),daemon=True)
        thread.start()
        return thread
    def status(self,plan,reason):
        return dict(backend=plan.api,device=plan.label,availableMiB=plan.free,layers=self.layers,reason=reason,native=bool(plan.module and self.layers))

def stop(process):
    if process and getattr(type(process),'managed_chat',False) is True:
        process.close()
        return
    if process and process.poll() is None:
        process.terminate()
        try:process.wait(timeout=4)
        except sp.TimeoutExpired:
            process.kill()
            process.wait()

def ready(process,abort,timeout):
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline=time.monotonic()+timeout
    while not abort.is_set() and process.poll() is None and time.monotonic()<deadline:
        try:
            with opener.open('http://127.0.0.1:17418/health',timeout=1) as response:
                if json.load(response).get('status')=='ok' and process.poll() is None:return True
        except (OSError,ValueError):pass
        abort.wait(.15)
    return False

def command(pick,model,host='127.0.0.1'):
    return pick.command('llama-server','-m',str(model),'--reasoning','off','-c','4096','-t','2',
            '--port','17418','--host',host,'--alias','qwen','--no-webui','--verbosity','4',
            *(['--timeout','25'] if host.endswith('.sock') else []),*pick.options())

def start(session,model,mode):
    from profiles import profile
    plan,reason=choose(mode,profile(model).key)
    if getattr(session,'personal',False) is not True:
        import quickchat
        if quickchat.start(session,model,plan,mode,reason):return
        raise ValueError('无法启动当前账户的本机对话，请检查运行目录和可用内存')
    if mode=='auto' and plan.api=='cuda':
        import quickchat
        if quickchat.start(session,model,plan):return
        plan,reason=Plan(),'CUDA 未能就绪，已改用 CPU'
    for pick in plan.attempts():
        if session.abort.is_set():raise ValueError('会话已关闭')
        ev=Evidence()
        args=command(pick,model)
        proc=None
        try:
            # Do not accept the health endpoint of an existing user's server.
            with socket.socket() as check:
                check.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
                check.bind(('127.0.0.1',17418))
            proc=sp.Popen(args,env=pick.env(),cwd=network.ROOT/'lib',stdout=sp.DEVNULL,stderr=sp.PIPE)
            ev.follow(proc)
            if ready(proc,session.abort,210 if pick.path else 72) and (not pick.path or ev.layers) and not session.abort.is_set():
                session.compute=ev.status(pick,reason)
                session.chat=proc
                return
        except OSError:pass
        finally:
            if proc is not session.chat:stop(proc)
        if pick.module:reason='已使用通用 CUDA'
        elif pick.path:reason='显存不足，已切换 CPU' if ev.oom else 'GPU 未能加载模型，已切换 CPU'
    raise ValueError('本机 Qwen 未能就绪，请检查可用内存和本机服务端口')
