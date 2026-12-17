"""Pause heavy work on battery. Store input choices, never permissions or OCR output."""
import json
import os
from pathlib import Path
import re
import stat

import battery
import workspace

class Paused(ValueError):
    def __init__(self,note,key):
        super().__init__(note)
        self.key=key

def watts():
    total = 0
    for pack in (battery.SYS/'class/power_supply').glob('*'):
        if (battery.field(pack/'type') != 'Battery' or battery.field(pack/'scope') == 'Device'
                or battery.field(pack/'present') == '0'):
            continue
        state = battery.field(pack/'status')
        if state in ('Full','Not charging'):
            continue
        value = battery.number(pack/'power_now')
        if state != 'Discharging' or not value:
            return None
        total += value
    return total / 1e6 if total else None

def low(reading):
    return bool(reading and reading.status=='使用电池' and reading.percent is not None and reading.percent<=15)

def advice(kind, count, *, seconds=None):
    reading = battery.read()
    if not low(reading):
        return ''
    # Planning ranges, not deadlines or measurements of incremental task energy.
    unit, minimum, maximum = {'web':('页',1,10), 'receipts':('页',1,15),
                              'photos':('张',.01,.2)}[kind]
    if seconds is not None:
        minimum, maximum = seconds*.5, seconds*2
    lo, hi = max(1,round(count*minimum)), max(2,round(count*maximum))
    power = watts()
    cost = '设备未报告功率，无法估算耗电。'
    if power:
        def energy(t):
            value = t*power/3.6
            return str(round(value)) if value>=1 else '不足 1'
        cost = f'按当前整机 {power:.1f} W 估算，约耗 {max(0,round(lo*power/3.6))}–{energy(hi)} mWh。'
        if energy(lo)==energy(hi):
            cost = f'按当前整机 {power:.1f} W 估算，耗电'+('不足 1' if energy(hi)=='不足 1' else '约 '+energy(hi))+' mWh。'
    basis = '按已完成进度' if seconds is not None else '粗略估计'
    label=getattr(reading,'label',str(reading.percent)+'%')
    return f'电量较低（{label}）。剩余 {count} {unit}，{basis}需 {lo}–{hi} 秒。{cost}建议接电后继续。'

def folder():
    return Path.home()/'.local/share/agentos/power-pauses'

def location(kind, key):
    if kind not in ('receipts','photos') or not isinstance(key,str) or not re.fullmatch('[0-9a-f]{64}',key):
        raise ValueError('暂存编号无效')
    return folder()/(kind+'-'+key+'.json')

def sync():
    fd = os.open(folder(),os.O_DIRECTORY|os.O_RDONLY|os.O_NOFOLLOW)
    try: os.fsync(fd)
    finally: os.close(fd)

def save(kind, data):
    body = json.dumps(data,ensure_ascii=False,sort_keys=True).encode()
    key = workspace.revision(body)
    path = location(kind,key)
    try:
        path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        if path.parent.is_symlink() or path.parent.stat().st_uid != os.getuid():
            raise ValueError('暂存目录无效')
        try: workspace.atomic(path,body,None)
        except FileExistsError: load(kind,key)
        sync()
    except OSError:
        raise ValueError('暂存失败，未继续。请检查可用空间与目录权限') from None
    return key

def load(kind,key):
    path = location(kind,key)
    try:
        if path.parent.is_symlink():raise ValueError('暂存目录无效')
        with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
            info = os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o077:
                raise ValueError('请检查暂存文件权限')
            body = f.read(workspace.MAX_TEXT+1)
        if workspace.revision(body)!=key:raise ValueError('暂存记录已变化，请重新选择')
        return json.loads(body)
    except OSError:raise ValueError('暂存记录不可用，请重新选择') from None

def listing(kind):
    entries = []
    if folder().is_symlink():return entries
    for path in folder().glob(kind+'-*.json'):
        key = path.stem.split('-',1)[1]
        try:
            data = load(kind,key)
            entries.append(dict(key=key,when=path.lstat().st_mtime,**data['selection']))
        except (ValueError,KeyError,OSError,TypeError):continue
    return sorted(entries,key=lambda x:-x['when'])

def forget(kind,key):
    path = location(kind,key)
    if path.parent.is_symlink():raise ValueError('暂存目录无效')
    path.unlink(missing_ok=True)
    sync()

def report():
    reading = battery.read()
    return dict(present=reading is not None,
                percent=reading.percent if reading else None,
                status=reading.status if reading else '',
                approximate=reading.approximate if reading else False,
                watts=watts() if reading and reading.status=='使用电池' else None,
                low=low(reading),threshold=15,
                paused={kind:len(listing(kind)) for kind in ('photos','receipts')})
