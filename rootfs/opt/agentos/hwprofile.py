"""Read-only capability discovery for the Agent and shell. Never return device IDs."""
import os
import platform
import shutil
from pathlib import Path

def layout(width,height,scale=1):
    if not width or not height or min(width,height,scale)<=0:
        return None
    return dict(width=width,height=height,scale=scale,
                orientation='portrait' if height>width else 'landscape' if width>height else 'square',
                workspace='single' if width<=760 else 'split')

def axes(raw,bits):
    # Linux exports capability bitmaps as native words, highest word first.
    mask=0
    for word in raw.split():
        mask=(mask<<bits)|int(word,16)
    return mask

def inputs(root,bits):
    names=('keyboard','pointer','touch','stylus')
    found=set()
    try:devices=list((root/'class/input').iterdir())
    except OSError:return dict.fromkeys(names)
    complete=True
    for item in devices:
        if not item.name.startswith('input'):continue
        try:
            def has(file,index):
                return bool(axes((item/file).read_text(),bits)&(1<<index))
            if all(has('capabilities/key',k) for k in (16,28,30,57)):found.add('keyboard')
            if has('capabilities/key',272) or has('properties',0):found.add('pointer')
            if has('properties',1) and (has('capabilities/key',330) or has('capabilities/abs',53)):
                found.add('touch')
            if has('capabilities/key',320):found.add('stylus')
        except (ValueError,OSError):
            complete=False
    return {k:True if k in found else False if complete else None for k in names}

def geometry(window=None):
    if window is None and not (os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY')):
        return None
    try:
        import gi
        gi.require_version('Gdk','3.0')
        from gi.repository import Gdk
        display=Gdk.Display.get_default() or Gdk.Display.open(None)
        if not display:return None
        if window and window.get_window():
            return layout(window.get_allocated_width(),window.get_allocated_height(),window.get_scale_factor())
        screen=display.get_primary_monitor() or display.get_monitor(0)
        if not screen:return None
        rect=screen.get_geometry()
        return layout(rect.width,rect.height,screen.get_scale_factor())
    except (ImportError,ValueError,RuntimeError):
        return None

def snapshot(window=None,sys=Path('/sys')):
    import android_control,gpu_devices
    arch=platform.machine().lower()
    def present(folder,pattern):
        try:return any(p.match(pattern) for p in (sys/folder).iterdir())
        except OSError:return None
    return dict(version=1,architecture={'amd64':'x86_64','arm64':'aarch64'}.get(arch,arch),
                kernel=platform.release(),display=geometry(window),gpu=gpu_devices.describe(sys),
                input=inputs(sys,64 if arch.endswith('64') else 32),
                devices=dict(audio_capture=present('class/sound','pcm*C*D*c'),
                             audio_output=present('class/sound','pcm*C*D*p'),
                             graphics=present('class/drm','renderD*'),
                             video=present('class/video4linux','video*')),
                runtime=dict(graphics_policy=os.getenv('AGENTOS_GRAPHICS','unknown'),
                             python=bool(shutil.which('python3')),rust=bool(shutil.which('rustc')),
                             agent=bool(shutil.which('tokencode')),android_bridge=android_control.configured()))
