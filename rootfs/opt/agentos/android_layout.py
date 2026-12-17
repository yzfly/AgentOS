"""Size the private disposable display. Never resize a configured Android device."""
from threading import Lock
import time

def canvas(width,height):
    if any(type(n) is not int or not 1<=n<=65535 for n in (width,height)):
        raise ValueError('窗口尺寸无效')
    # The guest panel is 720x1600. Android limits overrides to twice either axis.
    # Keep the same aspect ratio on large monitors and cap the work per frame.
    scale=min(1,1440/width,2400/height,(2073600/(width*height))**.5)
    return max(320,int(width*scale)),max(260,int(height*scale))

class LocalDisplay:
    def __init__(self,runtime):
        self.runtime=runtime
        self.lock=Lock()
        self.last=None

    def configure(self,app,target,active,launch=None):
        width,height=canvas(*target)
        with self.lock:
            if not active():return
            rt=self.runtime
            if (rt.serial!=app.serial or not rt.stream or rt.stream!=app.stream
                    or app.user not in rt.targets.values()):
                raise PermissionError('需要专用 Android 桌面')
            app.authorize()
            changed=self.last!=(width,height)
            if changed:
                if launch is None:
                    rt.check_input(app.reader)
                    app._focused()
                else:rt.check()
                if not active():return
                self.last=None
                app._adb('shell','wm','size',f'{width}x{height}')
                self.last=width,height
            if not active():return
            if launch is not None:
                launch()
                return
            # Do not start the activity again or replay an approved document.
            if changed:time.sleep(.08)
            if active():
                app._focused()
                app.reader.still=False
