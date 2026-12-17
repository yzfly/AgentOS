"""Read-only kernel driver names and render access. No device serial numbers."""
import os,stat,re
from pathlib import Path

DRIVERS={'i915':('intel','intel_hasvk'),'xe':('intel',),'amdgpu':('radeon',),'nouveau':('nouveau',)}
KNOWN=set(DRIVERS)|{'nvidia','virtio_gpu','virtio-pci','vmwgfx','qxl','bochs','simple-framebuffer','cirrus','msm','panfrost','panthor','v3d'}

def accessible(node):
    try:
        meta=node.lstat()
        return (stat.S_ISCHR(meta.st_mode) and os.major(meta.st_rdev)==226 and
                os.minor(meta.st_rdev)==int(node.name[7:]) and os.access(node,os.R_OK|os.W_OK))
    except (OSError,ValueError):return False

def describe(sys=Path('/sys'),dev=Path('/dev/dri')):
    cards={}
    try:entries=sorted((sys/'class/drm').iterdir())
    except OSError:return []
    for entry in entries:
        if not re.fullmatch(r'card[0-9]+|renderD[0-9]+',entry.name):continue
        try:
            device=(entry/'device').resolve(strict=True)
            driver=(device/'driver').readlink().name
        except (OSError,RuntimeError):continue
        record=cards.setdefault(device,dict(driver=driver if driver in KNOWN else 'other',
                             render=False,accessible=False))
        if entry.name.startswith('renderD'):
            record['render']=True
            record['accessible']|=accessible(dev/entry.name)
    return list(cards.values())

def manifests(directory):
    names={name for row in describe() if row['accessible'] for name in DRIVERS.get(row['driver'],())}
    return [path for name in sorted(names) if (path:=directory/(name+'_icd.json')).is_file()
            and (directory.parent/('libvulkan_'+name+'.so')).is_file()]
