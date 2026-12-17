"""Test an accessible render node and an actual GL context before enabling driver defaults."""
import ctypes as c
import os,stat,sys
from pathlib import Path

def safe_mode(cmdline=Path('/proc/cmdline')):
    try:return 'agentos.graphics=software' in cmdline.read_text().split()
    except OSError:return True

def has_device(root=Path('/dev/dri')):
    for node in root.glob('renderD[0-9]*'):
        try:
            s=node.lstat()
            if (stat.S_ISCHR(s.st_mode) and os.major(s.st_rdev)==226 and
                128<=os.minor(s.st_rdev)<192 and os.access(node,os.R_OK|os.W_OK)):
                return True
        except OSError:continue
    return False

def suitable(name):
    text=(name or '').strip().lower()
    return bool(text) and not any(x in text for x in (
        'llvmpipe','softpipe','swiftshader','software','swrast','lavapipe','virgl (llvm','zink (llvm'))

def renderer():
    # Called only in a disposable, unprivileged process. Do not import GL into PID 1.
    egl=c.CDLL('libEGL.so.1')
    gl=c.CDLL('libGLESv2.so.2')
    pointer,integer=c.c_void_p,c.c_int
    def api(lib,name,result,*args):
        f=getattr(lib,name)
        f.restype=result
        f.argtypes=args
        return f
    display=api(egl,'eglGetDisplay',pointer,pointer)(None)
    if not display or not api(egl,'eglInitialize',integer,pointer,pointer,pointer)(display,None,None):return
    # Pbuffer, ES 2.0, RGB8. Use the desktop's own default display.
    attrs=(integer*11)(0x3033,1,0x3040,4,0x3024,8,0x3023,8,0x3022,8,0x3038)
    cfg,count=pointer(),integer()
    if not api(egl,'eglChooseConfig',integer,pointer,pointer,pointer,integer,pointer)(
            display,attrs,c.byref(cfg),1,c.byref(count)) or not count.value:return
    surface=api(egl,'eglCreatePbufferSurface',pointer,pointer,pointer,pointer)(
        display,cfg,(integer*5)(0x3057,1,0x3056,1,0x3038))
    if not surface:return
    ctx=api(egl,'eglCreateContext',pointer,pointer,pointer,pointer,pointer)(
        display,cfg,None,(integer*3)(0x3098,2,0x3038))
    if not ctx:return
    if not api(egl,'eglMakeCurrent',integer,pointer,pointer,pointer,pointer)(display,surface,surface,ctx):return
    raw=api(gl,'glGetString',c.c_char_p,c.c_uint)(0x1f01)
    return raw.decode(errors='replace') if raw else None

def available():
    if safe_mode() or not has_device():return False
    try:return suitable(renderer())
    except (OSError,AttributeError):return False

if __name__=='__main__':
    sys.exit(0 if available() else 1)
