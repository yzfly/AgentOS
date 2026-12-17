"""Private playback positions and explicit, bounded searches inside the account workspace."""
import datetime as dt
import json
import math
import re
import os
from pathlib import Path
import stat
import threading
import time
import unicodedata
from zoneinfo import ZoneInfo

import localtime_config
import workspace as ws

VIDEO={'.webm','.mp4','.ogv','.m4v'}
AUDIO=ws.MEDIA-VIDEO
TYPES={'video':VIDEO,'audio':AUDIO,'media':ws.MEDIA,'pdf':{'.pdf'},
       'photo':{'.jpg','.jpeg','.png','.webp','.bmp','.gif'}}
MARK_LOCK=threading.Lock()

def scope(path):
    if not isinstance(path,str) or not path or Path(path).is_absolute() or any(part.startswith('.') for part in Path(path).parts):
        raise ValueError('请选择工作目录下的文件夹')
    return Path(path)

def identity(path):
    rel=scope(path)
    p=ws.inside(rel)
    if p!=ws.ROOT/rel or p.suffix.lower() not in ws.MEDIA:
        raise ValueError('请在工作目录中选择影音文件')
    info=p.stat()
    if not stat.S_ISREG(info.st_mode):raise ValueError('没有找到影音文件')
    version=(str(rel),info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)
    return ws.revision(json.dumps(version).encode())

def progress(d,save=False):
    key=identity(d.get('path'))
    file=Path.home()/'.local/share/agentos/playback.json'
    with MARK_LOCK:
        try:
            data=file.read_bytes()
            marks=json.loads(data)
            if not isinstance(marks,dict):raise ValueError('播放记录损坏')
        except FileNotFoundError:
            marks={}
            data=None
        if not save:return dict(version=key,seconds=marks.get(key,0))
        if key!=d.get('version'):return False
        seconds=d.get('seconds')
        if type(seconds) not in (int,float) or not 0<=seconds<=31536000 or not math.isfinite(seconds):
            raise ValueError('播放位置无效')
        if not seconds and key not in marks:return True
        marks.pop(key,None)
        if seconds:marks[key]=round(seconds,3)
        while len(marks)>128:del marks[next(iter(marks))]
        file.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        ws.atomic(file,json.dumps(marks).encode(),ws.revision(data) if data is not None else None)
        return True

def normalized(value):
    return unicodedata.normalize('NFC',value).casefold()

def period_bounds(period,zone):
    today=dt.datetime.now(zone).date()
    if period=='any':return None,None
    if period=='today':first,last=today,today+dt.timedelta(days=1)
    elif period=='yesterday':first,last=today-dt.timedelta(days=1),today
    elif period=='lastWeekend':
        last=today-dt.timedelta(days=today.weekday())
        first=last-dt.timedelta(days=2)
    else:raise ValueError('不支持的日期范围')
    return tuple(dt.datetime.combine(day,dt.time.min,tzinfo=zone) for day in (first,last))

def search(d,*,unfiled=False):
    start=time.monotonic()
    rel=scope(d.get('path'))
    query=d.get('query','')
    kind=d.get('kind','media')
    if not isinstance(query,str) or len(query)>120 or not isinstance(kind,str) or kind not in TYPES:
        raise ValueError('请检查关键词和文件类型')
    key=normalized(query.strip())
    zone=ZoneInfo(localtime_config.current())
    first,last=period_bounds(d.get('period','any'),zone)
    hits=[]
    seen=skipped=0
    limited=False
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    def walk(fd,folder,depth):
        nonlocal seen,skipped,limited
        with os.scandir(fd) as entries:
            for entry in entries:
                if limited:return
                if seen>=20000 or time.monotonic()-start>3:
                    limited=True
                    return
                seen+=1
                name=entry.name
                if name.startswith('.') or os.fsencode(name).decode('utf-8','ignore')!=name:continue
                try:
                    if entry.is_dir(follow_symlinks=False):
                        if depth>=24:
                            skipped+=1
                            continue
                        child=os.open(name,flags,dir_fd=fd)
                        try:walk(child,folder/name,depth+1)
                        finally:os.close(child)
                    elif Path(name).suffix.lower() in TYPES[kind] and key in normalized(name):
                        # Sorted photos must not consume the result slots for the next batch.
                        if unfiled and depth==1 and re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])',folder.name):continue
                        info=entry.stat(follow_symlinks=False)
                        if not stat.S_ISREG(info.st_mode):continue
                        local=dt.datetime.fromtimestamp(info.st_mtime,zone)
                        if first and not first<=local<last:continue
                        hits.append(dict(name=name,path=str(folder/name),size=info.st_size,
                            modified=local.strftime('%Y-%m-%d %H:%M'),mtime=info.st_mtime))
                        if len(hits)>=200:
                            limited=True
                            return
                except (OSError,OverflowError):skipped+=1
    try:
        fd=os.open(ws.ROOT,flags)
        try:
            for part in rel.parts:
                child=os.open(part,flags,dir_fd=fd)
                os.close(fd)
                fd=child
            walk(fd,rel,0)
        finally:os.close(fd)
    except OSError:raise ValueError('文件夹不可用，请重新选择') from None
    hits.sort(key=lambda x:(-x['mtime'],x['path']))
    return dict(items=hits,scope=str(rel),skipped=skipped,limited=limited,zone=zone.key,
                start=first.date().isoformat() if first else None,
                end=(last.date()-dt.timedelta(days=1)).isoformat() if last else None,
                elapsedMs=round((time.monotonic()-start)*1000,1))
