"""Check ext4 inventory directly. Apply original ownership without privileged mounts."""
from pathlib import Path
import json,stat,subprocess,os
meta=json.loads(Path('attributes.json').read_bytes())
dirs=['.']+[n for n,v in meta.items() if stat.S_ISDIR(v[0])]
assert not any(set(n).intersection('"\r\n\\') for n in dirs)
Path('dirs').write_text(''.join('ls -p "/'+n+'"\n' for n in dirs))
for fix in (True,False):
 rows=subprocess.check_output(['debugfs','-f','dirs','root.ext4'],text=True)
 changes=[];seen=set()
 for row in rows.splitlines():
  if row.startswith('debugfs: ls -p "/'):
   parent=Path(row.split('"/',1)[1][:-1]);continue
  if not row:continue
  _,ino,mode,u,g,name,size,_=row.split('/')
  if not int(ino) or name in ('.','..'):continue
  path=str(parent/name)
  assert path in meta and path not in seen,path
  seen.add(path)
  want=meta[path]
  for field,current,expected in zip(['mode','uid','gid'],[int(mode,8),int(u),int(g)],want):
   if current!=expected:
    assert fix and stat.S_IFMT(int(mode,8))==stat.S_IFMT(want[0]),(path,field,current,expected)
    changes.append('set_inode_field <'+str(int(ino))+'> '+field+' '+str(expected)+'\n')
 assert seen==set(meta),list(set(meta)-seen)[:10]
 if changes:
  Path('fix').write_text(''.join(changes))
  with open('fix.log','w') as log:subprocess.run(['debugfs','-w','-f','fix','root.ext4'],check=True,stdout=log)
 print('EXT4_ENTRIES',len(seen),'CHANGES',len(changes))
