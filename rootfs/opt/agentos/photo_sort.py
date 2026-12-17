"""Account-local photo moves. Preview tokens are short-lived and never authorize a replacement."""
import ctypes
import datetime
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import stat
import threading
import time
from contextlib import contextmanager
from zoneinfo import ZoneInfo

import localtime_config
import media_library
import workspace
import power_tasks

_LOCK=threading.Lock()
_PREVIEWS={}
_FLAGS=os.O_DIRECTORY|os.O_RDONLY|os.O_NOFOLLOW

@contextmanager
def directory(path):
    fd=os.open(workspace.ROOT,_FLAGS)
    try:
        for part in media_library.scope(str(path)).parts:
            nxt=os.open(part,_FLAGS,dir_fd=fd)
            os.close(fd)
            fd=nxt
        yield fd
    finally:os.close(fd)

def version(info):
    if not stat.S_ISREG(info.st_mode):raise ValueError('只支持普通照片文件')
    return [info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns]

def identity(path):
    with directory(path.parent) as fd:
        return version(os.stat(path.name,dir_fd=fd,follow_symlinks=False))

def rename(source,target,expected):
    # Linux RENAME_NOREPLACE checks the destination in the same operation as the move.
    libc=ctypes.CDLL(None,use_errno=True)
    op=getattr(libc,'renameat2',None)
    if op is None:
        # The musl image lacks the wrapper. Use the same Linux operation, never plain rename.
        number={'x86_64':316,'aarch64':276}.get(os.uname().machine)
        if number is None or ctypes.sizeof(ctypes.c_long)!=8:
            raise ValueError('当前系统无法安全移动文件')
        libc.syscall.restype=ctypes.c_long
        def op(src,name,dst,new,flags):
            return libc.syscall(ctypes.c_long(number),ctypes.c_long(src),ctypes.c_char_p(name),
                                ctypes.c_long(dst),ctypes.c_char_p(new),ctypes.c_long(flags))
    with directory(source.parent) as src,directory(target.parent) as dst:
        info=os.stat(source.name,dir_fd=src,follow_symlinks=False)
        if version(info)!=expected:raise ValueError('文件已经变化')
        if op(src,os.fsencode(source.name),dst,os.fsencode(target.name),1):
            raise OSError(ctypes.get_errno(),'移动未完成')
        os.fsync(dst)
        os.fsync(src)

def ledger():
    return Path.home()/'.local/share/agentos/photo-moves'

def save(record):
    folder=ledger()
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    file=folder/(record['id']+'.json')
    data=json.dumps(record,ensure_ascii=False).encode()
    workspace.atomic(file,data,workspace.revision(file.read_bytes()) if file.exists() else None)
    fd=os.open(folder,_FLAGS)
    try:os.fsync(fd)
    finally:os.close(fd)

def journals():
    for file in sorted(ledger().glob('*.json'),reverse=True):
        record=json.loads(file.read_bytes())
        if record['state']!='undone':yield record

def pending(move=None):
    # Only a specifically requested deferred batch can bypass the latest active batch.
    latest=True
    for record in journals():
        if record['state']=='deferred':
            if move==record['id']:return record
        elif latest:
            if move is None or move==record['id']:return record
            latest=False

def deferred():
    return [dict(id=r['id'],count=len(r['rows']),sample=r['rows'][0]['source'])
            for r in journals() if r['state']=='deferred']

def review(record,rows):
    # Bind a decision to the same ledger and the file versions visible in the review.
    versions=[]
    for r in rows:
        for key in ('source','target','alternate'):
            if key not in r:continue
            try:versions.append(identity(Path(r[key])))
            except (ValueError,OSError):versions.append(None)
    return workspace.revision(json.dumps([record,rows,versions],sort_keys=True).encode())

def preview(d):
    root=media_library.scope(d.get('path'))
    files=media_library.search(dict(path=str(root),kind='photo',query=d.get('query',''),period=d.get('period','any')),unfiled=True)
    rows=[]
    zone=ZoneInfo(files['zone'])
    for item in files['items']:
        path=Path(item['path'])
        try:info=identity(path)
        except (OSError,ValueError):
            files['skipped']+=1
            continue
        month=datetime.datetime.fromtimestamp(info[3]/1e9,zone).strftime('%Y-%m')
        rows.append(dict(path=str(path),month=month,version=info))
    now=time.monotonic()
    for key in list(_PREVIEWS):
        if now-_PREVIEWS[key]['created']>900:del _PREVIEWS[key]
    while len(_PREVIEWS)>=8:del _PREVIEWS[next(iter(_PREVIEWS))]
    token=secrets.token_hex(16)
    selection=dict(path=str(root),query=d.get('query',''),period=d.get('period','any'))
    saved=d.get('powerKey')
    restored={}
    if saved:
        draft=power_tasks.load('photos',saved)
        if draft['selection']!=selection or draft['rows']!=rows:
            raise ValueError('照片或范围已变化，请重新预览。暂存的选择没有应用')
        restored['months']=draft['months']
    _PREVIEWS[token]=dict(created=now,root=root,rows=rows,selection=selection,saved=saved)
    return dict(**restored,token=token,scope=str(root),zone=files['zone'],limited=files['limited'],skipped=files['skipped'],
        rows=[dict(path=r['path'],month=r['month']) for r in rows])

def exists(path):
    try:
        with directory(path.parent) as fd:os.stat(path.name,dir_fd=fd,follow_symlinks=False)
    except FileNotFoundError:return False
    return True

def resolve(data):
    plan=_PREVIEWS.get(data.get('token'))
    if not plan or time.monotonic()-plan['created']>900:raise ValueError('预览已过期，请重新查找')
    chosen=data.get('months')
    if type(chosen)!=list or len(chosen)!=len(plan['rows']):raise ValueError('请重新预览')
    rows=[]
    used=set()
    for entry,month in zip(plan['rows'],chosen):
        if month is None:continue
        if not isinstance(month,str) or not re.fullmatch('[0-9]{4}-(0[1-9]|1[0-2])',month):raise ValueError('请检查月份')
        source=Path(entry['path'])
        directory_path=plan['root']/month
        target=directory_path/source.name
        if source==target:continue
        if identity(source)!=entry['version']:raise ValueError('照片已变化，请重新查找')
        index=1
        while target in used or exists(target):
            index+=1
            if index>1000:raise ValueError('同名文件过多，请换一个月份')
            target=directory_path/(source.stem+' ('+str(index)+')'+source.suffix)
        used.add(target)
        rows.append(dict(source=str(source),target=str(target),version=entry['version']))
    return rows

def public(rows):
    return [dict(source=r['source'],target=r['target']) for r in rows]

def same(path,entry):
    try:return identity(path)==entry['version']
    except (OSError,ValueError):return False

def candidate(source,index):
    suffix=' (恢复 '+str(index)+')'+source.suffix
    stem=source.stem
    while stem and len(os.fsencode(stem+suffix))>255:stem=stem[:-1]
    return source.with_name(stem+suffix)

def completed(entry):
    source=Path(entry['source'])
    if same(source,entry):return source
    if 'alternate' in entry:
        alternate=candidate(source,entry['alternate'])
        if same(alternate,entry):return alternate

def recovery(record):
    # A proposal never authorizes a path supplied by the caller.
    used={Path(r['source']) for r in record['rows']}
    result=[]
    for entry in record['rows']:
        source,target=Path(entry['source']),Path(entry['target'])
        row=dict(source=str(source),target=str(target))
        result.append(row)
        try:
            if completed(entry):row['reason']='restored'
            elif not exists(target):row['reason']='missing'
            elif not same(target,entry):row['reason']='changed'
            elif not exists(source):
                with directory(source.parent):row['reason']='retry'
            else:
                row['reason']='blocked'
                for index in range(1,1001):
                    alt=candidate(source,index)
                    if alt in used or exists(alt):continue
                    used.add(alt)
                    row.update(reason='occupied',alternate=str(alt),index=index)
                    break
        except (OSError,ValueError):row['reason']='blocked'
    return result

def describe(record):
    if not record:return None
    data=dict(id=record['id'],state=record['state'],rows=public(record['rows']))
    if record['state'] in ('partial','deferred'):
        data['recovery']=recovery(record)
        data['review']=review(record,data['recovery'])
        if record.get('deferredAt'):data['deferredAt']=record['deferredAt']
    if record.get('recovered'):data['recovered']=record['recovered']
    return data

def restore(record,choices=None):
    if choices is not None:
        if record['state'] not in ('partial','deferred'):raise ValueError('请先尝试恢复到原位置')
        plan=[r for r in recovery(record) if 'alternate' in r]
        if not plan or plan!=choices:raise ValueError('恢复清单已变化，请重新核对')
        selected={r['source']:r for r in plan}
        for entry in record['rows']:
            if entry['source'] in selected:entry['alternate']=selected[entry['source']]['index']
        # Persist the chosen names first so a restart can recognize completed moves.
        save(record)
    remaining=[]
    for entry in reversed(record['rows']):
        source,target=Path(entry['source']),Path(entry['target'])
        try:
            if choices is not None and entry['source'] not in selected:
                remaining.append(entry)
                continue
            dest=completed(entry)
            if not dest:
                dest=source if choices is None else candidate(source,entry['alternate'])
                rename(target,dest,entry['version'])
            if dest!=source:
                record.setdefault('recovered',[]).append(dict(source=str(source),path=str(dest)))
        except (OSError,ValueError):remaining.append(entry)
    if remaining:
        record.update(rows=list(reversed(remaining)),state='deferred' if record['state']=='deferred' else 'partial')
    else:
        for path,device,inode in record['created']:
            p=Path(path)
            try:
                with directory(p.parent) as fd:
                    info=os.stat(p.name,dir_fd=fd,follow_symlinks=False)
                    if (info.st_dev,info.st_ino)==(device,inode):os.rmdir(p.name,dir_fd=fd)
            except OSError:pass
        record['state']='undone'
    save(record)
    return describe(record)

def check_power(data,rows):
    note=power_tasks.advice('photos',len(rows))
    if not note or data.get('low') is True:return ''
    if data.get('checkpoint') is not True:return note+' 未移动照片。'
    plan=_PREVIEWS[data['token']]
    plan['saved']=power_tasks.save('photos',dict(selection=plan['selection'],rows=plan['rows'],months=data['months']))
    return note+' 已暂存勾选和月份，尚未移动。'

def apply(data):
    if data.get('allow') is not True:raise ValueError('请先确认整理清单')
    rows=resolve(data)
    if not rows or public(rows)!=data.get('confirmed'):raise ValueError('清单或目标已变化，请刷新预览')
    current=pending()
    if current and current['state']!='done':raise ValueError('请先恢复上次未完成的整理')
    note=check_power(data,rows)
    if note:raise ValueError(note)
    plan=_PREVIEWS[data['token']]
    record=dict(id=str(time.time_ns())+'-'+secrets.token_hex(5),rows=rows,state='pending',created=[])
    save(record)
    del _PREVIEWS[data['token']]
    try:
        for folder in sorted({Path(r['target']).parent for r in rows}):
            with directory(folder.parent) as parent:
                try:os.mkdir(folder.name,0o700,dir_fd=parent)
                except FileExistsError:continue
                info=os.stat(folder.name,dir_fd=parent,follow_symlinks=False)
                record['created'].append([str(folder),info.st_dev,info.st_ino])
                os.fsync(parent)
        save(record)
        for entry in rows:rename(Path(entry['source']),Path(entry['target']),entry['version'])
        record['state']='done'
        save(record)
        if plan['saved']:
            try:power_tasks.forget('photos',plan['saved'])
            except (ValueError,OSError):pass
        return describe(record)
    except (OSError,ValueError):
        result=restore(record)
        if result['state']=='partial':raise ValueError('部分照片未恢复，请检查冲突后重试撤销')
        raise ValueError('整理未完成，原照片已保留，请重新预览')

@contextmanager
def serialize(op):
    # The GUI and an interactive headless client may share a home.
    with _LOCK:
        if op not in ('photosApply','photosUndo'):
            yield
            return
        folder=ledger()
        folder.mkdir(mode=0o700,parents=True,exist_ok=True)
        fd=os.open(folder,_FLAGS)
        try:
            try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:raise ValueError('本账户正在整理照片，请稍后重试') from None
            yield
        finally:os.close(fd)

def dispatch(op,data):
    with serialize(op):
        try:
            if op=='photosPreview':return preview(data)
            if op=='photosPlan':return public(resolve(data))
            if op=='photosPower':return check_power(data,resolve(data))
            if op=='photosApply':return apply(data)
            if op=='photosDeferred':return deferred()
            if op=='photosHistory':return describe(pending(data.get('move')))
            if op=='photosUndo':
                record=pending(data.get('id'))
                if not record or record['id']!=data.get('id'):raise ValueError('整理记录已变化，请刷新')
                if 'review' in data and data['review']!=describe(record).get('review'):
                    raise ValueError('恢复清单已变化，请重新核对')
                if 'defer' in data:
                    if (data['defer'] is not True or data.get('approved') is not True or
                            'alternates' in data or record['state']!='partial' or not data.get('review')):
                        raise ValueError('请先核对待恢复的照片')
                    record.update(state='deferred',deferredAt=int(time.time()))
                    save(record)
                    return describe(record)
                if 'alternates' in data:
                    if data.get('approved') is not True or not data['alternates']:raise ValueError('请确认恢复清单')
                    return restore(record,data['alternates'])
                return restore(record)
            raise ValueError('未知操作')
        except OSError:raise ValueError('请检查目录、文件变动与权限，再重新预览') from None
