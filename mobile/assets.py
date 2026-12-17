from pathlib import Path
import sys,gi
gi.require_version('Rsvg','2.0')
gi.require_version('GdkPixbuf','2.0')
from gi.repository import GdkPixbuf
base=Path(sys.argv[1])
for name,target,dim in [('rootfs/opt/agentos/tide.svg','res/drawable-nodpi/tide.png',1440),('brand/app.svg','res/drawable-nodpi/agentos.png',384),
                        ('rootfs/opt/agentos/companion.svg','res/drawable-nodpi/assistant.png',420)]:
    img=GdkPixbuf.Pixbuf.new_from_file_at_scale(name,dim,dim,True)
    img.savev(str(base/target),'png',[],[])
sys.dont_write_bytecode=True
sys.path.insert(0,'rootfs/opt/agentos')
from catalog import ASSETS
with (base/'assets/models.txt').open('a') as f:
    for name,url,digest in ASSETS['whisper']:
        print('whisper','whisper/'+name,digest,url,file=f)
    for name,url,digest in ASSETS['qwen']:
        print('qwen',name,digest,url,file=f)
(base/'assets/qwen-files.txt').write_bytes(Path('mobile/install/files.txt').read_bytes())
