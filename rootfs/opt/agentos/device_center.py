"""Session-owned display, sound and system device management."""
import json,os,re,subprocess as sp,socket,threading,time,uuid
from pathlib import Path
import network

def run(*args):
    try:
        p=sp.run(args,capture_output=True,text=True,errors='replace',env=dict(os.environ,LC_ALL='C'),timeout=5)
    except (OSError,sp.TimeoutExpired):
        raise ValueError('设备服务未响应，请刷新后重试')
    if p.returncode:raise ValueError('设备状态已经变化，或驱动不支持该操作')
    return p.stdout.strip()

def outputs(raw):
    items=[]
    current=None
    for line in raw.splitlines():
        if not line.startswith(' '):
            current=None
            m=re.match(r'^([A-Za-z0-9_.][A-Za-z0-9_.:-]*) connected (.*)',line)
            if not m:continue
            info=m[2].split('(')[0]
            geo=re.search(r'(\d+)x(\d+)\+(-?\d+)\+(-?\d+)',info)
            rot=next((k for k in ('left','right','inverted') if k in info.split()),'normal')
            current=dict(name=m[1],active=bool(geo),primary='primary' in info,mode='',rate='',rotate=rot,
                         pos='x'.join(geo.groups()[2:]) if geo else '',modes={})
            items.append(current)
        elif current and (fields:=line.split()) and re.fullmatch(r'[A-Za-z0-9_][\w.+-]*',fields[0]):
            for token in fields[1:]:
                rate=token.strip('*+')
                if not re.fullmatch(r'\d+(?:\.\d+)?',rate):continue
                current['modes'].setdefault(fields[0],[]).append(rate)
                if '*' in token:current.update(mode=fields[0],rate=rate)
    return items

class Display:
    def __init__(self):
        self.lock=threading.RLock()
        self.trial=None
        self.message=''
    def read(self):
        with self.lock:
            try:items=outputs(run('xrandr','--query'))
            except ValueError:items=[]
            if self.trial and not self.valid(items):
                self.restore(self.trial[0])
                return self.read()
            remaining=max(0,int(1000*(self.deadline-time.monotonic()))) if self.trial else 0
            return dict(outputs=items,pending=self.trial[0] if self.trial else '',remaining=remaining,notice=self.message)

    def valid(self,items):
        if time.monotonic()>=self.deadline or {x['name'] for x in items}!=self.connected:return False
        current=next((x for x in items if x['name']==self.target['name']),None)
        if not current or not any(x['active'] for x in items):return False
        if self.target.get('off') is True:return not current['active']
        return current['active'] and all(current[k]==self.target[k] for k in ('mode','rate','rotate'))

    def restore(self,key,keep=False):
        with self.lock:
            if not self.trial or key!=self.trial[0]:return False
            if keep:
                try:ok=self.valid(outputs(run('xrandr','--query')))
                except ValueError:ok=False
                if not ok:
                    self.restore(key)
                    return False
            _,args,timer=self.trial
            timer.cancel()
            self.trial=None
            if keep:self.message='本次登录使用新设置'
            else:
                try:
                    run(*args)
                    # xrandr can exit successfully even if the previous output vanished.
                    if not any(x['active'] for x in outputs(run('xrandr','--query'))):raise ValueError()
                    self.message='已恢复之前的显示设置'
                except ValueError:
                    try:run('xrandr','--auto');self.message='已按驱动建议恢复显示'
                    except ValueError:self.message='无法恢复，重新登录可重置显示'
            return True
    def apply(self,d):
        with self.lock:
            if self.trial:raise ValueError('请先确认上次显示调整')
            items=self.read()['outputs']
            item=next((x for x in items if x['name']==d.get('name')),None)
            if not item:raise ValueError('显示器已断开')
            active=[x for x in items if x['active']]
            if any(not x['mode'] for x in active):raise ValueError('无法确定原显示模式，已保留当前设置')
            revert=['xrandr']
            for x in items:
                revert.extend(['--output',x['name']])
                if not x['active']:revert.append('--off')
                else:
                    revert.extend(['--mode',x['mode'],'--rate',x['rate'],'--rotate',x['rotate'],'--pos',x['pos']])
                    if x['primary']:revert.append('--primary')
            args=['--output',item['name']]
            if d.get('off') is True:
                if not any(x!=item for x in active):raise ValueError('请保留至少一个可用屏幕')
                args.append('--off')
            else:
                mode,rate,rotation=d.get('mode'),d.get('rate'),d.get('rotate')
                if rate not in item['modes'].get(mode,[]) or rotation not in ('left','normal','right','inverted'):
                    raise ValueError('请选择当前屏幕支持的模式')
                args+=['--mode',mode,'--rate',rate,'--rotate',rotation]
                if not item['active'] and active:args+=['--right-of',active[0]['name']]
            run('xrandr','--dryrun',*args)
            key=uuid.uuid4().hex
            timer=threading.Timer(15,self.restore,(key,))
            timer.daemon=True
            self.trial=(key,revert,timer)
            self.message=''
            self.target=dict(d)
            self.connected={x['name'] for x in items}
            try:run('xrandr',*args)
            except ValueError:self.restore(key);raise
            self.deadline=time.monotonic()+15
            timer.start()
            return key

def sound():
    result={}
    for kind in ('sink','source'):
        result[kind]=[]
        try:
            default=run('pactl','get-default-'+kind)
            for item in json.loads(run('pactl','-f','json','list',kind+'s')):
                name=item['name']
                if name.endswith('.monitor') or name=='auto_null':continue
                channels=[v['value'] for v in item['volume'].values()]
                if not channels:continue
                result[kind].append(dict(name=name,label=item['description'],selected=name==default,
                    percent=round(max(channels)*100/65536),muted=bool(item['mute'])))
        except (ValueError,KeyError,TypeError):pass
    return result

def change_sound(d):
    kind=d.get('kind')
    if kind not in ('sink','source'):raise ValueError('请选择输入或输出')
    name=d.get('name')
    if not any(x['name']==name for x in sound()[kind]):raise ValueError('音频设备已断开')
    op=d['action']
    if op=='select':
        run('pactl','set-default-'+kind,name)
        # Leave ongoing microphone capture on its authorized device.
        if kind=='sink':
            for stream in json.loads(run('pactl','-f','json','list','sink-inputs')):
                try:run('pactl','move-sink-input',str(int(stream['index'])),name)
                except ValueError:pass
    elif op=='mute' and type(d.get('value')) is bool:
        run('pactl','set-'+kind+'-mute',name,'1' if d['value'] else '0')
    elif op=='level' and type(d.get('value')) is int and 0<=d['value']<=100:
        run('pactl','set-'+kind+'-volume',name,str(d['value'])+'%')
    else:raise ValueError('请选择 0 到 100 的音量')
    return sound()

def quick(light,name,changes):
    """Only the unambiguous backlight or system default output. No network probes."""
    if light:
        lamps=hardware(dict(action='lights'))
        if changes:
            if len(lamps)!=1 or lamps[0]['name']!=name:raise ValueError('背光设备已更改')
            lamps=hardware(dict(action='brightness',name=name,value=changes['brightness']))
        return lamps[0] if len(lamps)==1 else None
    state=sound()
    for op,value in changes.items():
        if not any(x['selected'] and x['name']==name for x in state['sink']):
            raise ValueError('输出设备已更改')
        state=change_sound(dict(action=op,kind='sink',name=name,value=value))
    return next((x for x in state['sink'] if x['selected']),None)

def hardware(d):
    try:
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(40)
            client.connect('/run/agentos/hardware.sock')
            client.sendall(json.dumps(d,ensure_ascii=False).encode()+b'\n')
            res=json.loads(client.makefile('rb').readline(131072))
    except (OSError,ValueError):raise ValueError('设备服务未连接，请检查驱动或重新登录')
    if 'error' in res:raise ValueError(res['error'])
    return res['data']

class Center:
    def __init__(self):
        self.display=Display()
    def handle(self,d):
        action=d.get('action','list')
        if action=='list':
            try:state=hardware(dict(action='list'))
            except ValueError as e:state=dict(unavailable=str(e),lights=[],links=[],bt=None)
            return dict(**state,**self.display.read(),**sound(),connectivity=network.check_state())
        if action=='display-state':return self.display.read()
        if action=='display-info':
            try:state=dict(lights=hardware(dict(action='lights')))
            except ValueError as e:state=dict(unavailable=str(e),lights=[])
            return dict(**state,**self.display.read())
        if action=='display':return self.display.apply(d)
        if action=='sound-state':return sound()
        if action in ('keep','restore'):
            if not self.display.restore(d.get('key'),action=='keep'):raise ValueError('确认已过期，已请求恢复显示')
            return True
        if action in ('level','select','mute'):return change_sound(d)
        if action=='connectivity':return network.check_state()
        if action=='probe':return network.check_once()
        if action in ('up','down','dhcp','join'):
            network.invalidate_check()
        return hardware(d)
