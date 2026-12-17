"""Verified Qwen choices for one Linux host session. No state shared between launches."""
from dataclasses import dataclass
from pathlib import Path
import hashlib,os
import catalog

@dataclass(frozen=True)
class Profile:
    name:str
    title:str
    key:str
    layers:int
    minimum:int
    download:str

    ram:int=0

LIGHT=Profile('0.6b','Qwen3 0.6B','chat',29,1536,'610 MiB')
SMALL=Profile('0.8b','Qwen3.5 0.8B','chat35-0.8b',25,1536,'508 MiB',1536)
MID=Profile('2b','Qwen3.5 2B','chat35-2b',25,3072,'1.19 GiB',3072)
LARGE=Profile('4b','Qwen3.5 4B','chat35-4b',33,5120,'2.55 GiB',5120)
OLD=Profile('qwen3-4b','Qwen3 4B','chat-4b',37,4608,'2.33 GiB',5120)
CHOICES={p.name:p for p in (SMALL,MID,LARGE,LIGHT,OLD)}
BY_KEY={p.key:p for p in CHOICES.values()}
MIN_RAM=LARGE.ram

@dataclass(frozen=True)
class Model:
    path:Path
    profile:Profile
    def __str__(self):return str(self.path)
    def __fspath__(self):return os.fspath(self.path)

def profile(model):
    return model.profile if isinstance(model,Model) else LIGHT

def memory():
    """Available MiB, including lower cgroup limits where visible."""
    try:
        available=int(Path('/proc/meminfo').read_text().split('MemAvailable:')[1].split()[0])*1024
        root=Path('/sys/fs/cgroup')
        paths={root}
        for line in Path('/proc/self/cgroup').read_text().splitlines():
            if line.startswith('0::/'):
                rel=Path(line[4:])
                if not rel.is_absolute() and '..' not in rel.parts:
                    paths.update(root/p for p in (rel,*rel.parents))
        for cg in paths:
            if (cg/'memory.max').exists():
                cap=(cg/'memory.max').read_text().strip()
                if cap!='max':
                    available=min(available,int(cap)-int((cg/'memory.current').read_text()))
        return max(0,available//1048576)
    except (ValueError,OSError,IndexError):return 0

def cached(p):
    return catalog.STORE/p.key/'chat.gguf'

def rank(backend,probe,ram,available,cores=None):
    # A usable cached model takes precedence over a new multi-GB download.
    known=[p for p in (LARGE,OLD,MID,SMALL,LIGHT) if p.ram<=ram and p in available]
    options=known or [p for p in (LARGE,MID,SMALL,LIGHT) if p.ram<=ram]
    if len(options)==1:return options[0]
    if backend!='cpu':
        for p in options:
            if probe(backend,p.key)['backend'] in ('cuda','vulkan'):return p
    if cores is None:
        from cpu import batch_threads
        cores=batch_threads()
    # Do not auto-load the largest model on a CPU-only first start.
    if cores>=4 and ram>=6144 and MID in options:return MID
    if SMALL in options:return SMALL
    if LIGHT in options:return LIGHT
    return min(options,key=lambda p:p.ram)

def pick(request,backend,probe,ram):
    if request!='auto':return CHOICES[request]
    return rank(backend,probe,ram,[p for p in CHOICES.values() if cached(p).is_file()])

def choose(args,gpu):
    if args.model and args.chat_model=='auto':return LIGHT
    return pick(args.chat_model,args.backend,gpu.check_gpu,memory())

def verify(path,p):
    if not path.is_file():raise ValueError('请先准备 '+p.title+'，运行 ./agentos prepare --chat-model '+p.name)
    expected=catalog.ASSETS[p.key][0][2]
    result=hashlib.sha256()
    with path.open('rb') as file:
        while chunk:=file.read(1024*1024):result.update(chunk)
    if result.hexdigest()!=expected:raise ValueError(p.title+' 校验失败，请检查文件')
    return Model(path,p)

def load(args,p,tell):
    try:
        if p.ram and memory()<p.ram:
            raise ValueError(p.title+f' 需要至少 {p.ram/1024:g} GiB 可用内存')
        path=args.model.resolve() if args.model else cached(p)
        if args.action=='prepare' and not args.model and not path.exists():
            tell('下载并校验 '+p.title+'，约 '+p.download+'…')
            if not catalog.guard.acquire(False):raise ValueError('已有下载任务')
            catalog.install(p.key)
            if not path.is_file():raise ValueError(catalog.status.get(p.key,'下载未完成'))
        return verify(path,p)
    except (OSError,ValueError) as exc:
        if args.chat_model!='auto' or p==LIGHT or args.model:raise
        fallback=next((pr for pr in (SMALL,LIGHT) if pr!=p and cached(pr).is_file() and pr.ram<=memory()),LIGHT)
        tell(p.title+' 暂不可用，尝试 '+fallback.title+' · '+str(exc))
        from types import SimpleNamespace
        return load(SimpleNamespace(chat_model=fallback.name,model=None,action=args.action),fallback,tell)

def details(active,locked=False):
    ram=memory()
    return dict(active=active.name if active else None,ramMiB=ram,minimumMiB=MIN_RAM,
                options=[dict(id=p.name,key=p.key,title=p.title,ram=p.ram,vram=p.minimum,size=p.download,mb=catalog.LIMIT[p.key])
                         for p in CHOICES.values() if not locked or p==active],
                locked=locked,lowMemory=ram<MIN_RAM)

def ready_model(path,choice):
    if choice.ram and memory()<choice.ram:
        raise ValueError(choice.title+f' 需要至少 {choice.ram/1024:g} GiB 可用内存')
    return verify(path,choice)
