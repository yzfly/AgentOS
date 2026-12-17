"""Bound prompt evaluation workers. Keep the existing small decode pool."""
from pathlib import Path
import os

def allowance(allowed, sysfs, cgroup):
    limit=len(allowed)
    try:
        quota,period=(cgroup/'cpu.max').read_text().split()
        if quota!='max':
            limit=min(limit,max(1,int(quota)//int(period)))
    except (OSError,ValueError,ZeroDivisionError):
        pass
    if limit<=2:return max(1,limit)
    # Reserve at least one logical CPU for the desktop on smaller hosts.
    try:
        cores={(sysfs/f'cpu{cpu}/topology/thread_siblings_list').read_text().strip()
               for cpu in allowed}
        if '' in cores:return 2
        return min(4,limit-1,max(2,len(cores)))
    except OSError:return 2

def batch_threads():
    try:allowed=os.sched_getaffinity(0)
    except (OSError,AttributeError):return 2
    root=Path('/sys/fs/cgroup')
    try:
        for line in Path('/proc/self/cgroup').read_text().splitlines():
            if not line.startswith('0::/'):continue
            relative=Path(line[4:])
            if '..' not in relative.parts and not relative.is_absolute() and (root/relative/'cpu.max').exists():
                root=root/relative
    except OSError:pass
    return allowance(allowed,Path('/sys/devices/system/cpu'),root)
