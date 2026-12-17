"""Console device settings. Inspect and plan without sending a change or a probe."""
import json, os, sys, termios, time
import device_center as center

def snapshot():
    if os.getenv('AGENTOS_HEADLESS')!='1':
        return center.Center().handle({'action':'list'})
    try:
        state=center.hardware({'action':'list'})
    except ValueError as exc:
        state=dict(lights=[],links=[],bt=None,unavailable=str(exc))
    return dict(**state,**center.sound(),outputs=[],displaySession=False,connectivity=center.network.check_state())

def configure(parser):
    parser.description='不带参数查看设备。操作前显示影响，需本人在终端确认。--plan 只预览。'
    parser.add_argument('--plan',action='store_true',help='只打印计划，不更改设备或发起探测')
    subs=parser.add_subparsers(dest='area')
    def sub(key,note):
        return subs.add_parser(key,help=note)
    for key,note in (('output','系统输出'),('mic','麦克风')):
        p=sub(key,note)
        p.add_argument('setting',choices=['level','mute','unmute','select'])
        p.add_argument('percent',nargs='?',type=int)
        p.add_argument('--name',help='设备名，默认使用当前设备')
    p=sub('brightness','调节背光')
    p.add_argument('percent',type=int)
    p.add_argument('--name',help='有多块背光时指定设备名')
    p=sub('net','有线或无线网卡')
    p.add_argument('setting',choices=['up','down','dhcp','scan','join'])
    p.add_argument('name',help='网卡名')
    p.add_argument('address',nargs='?',help='加入无线网络时填 scan 返回的接入点 MAC 地址')
    p=sub('bt','蓝牙设备')
    p.add_argument('setting',choices=['on','off','scan','pair','connect','disconnect','remove'])
    p.add_argument('address',nargs='?',help='设备地址')
    sub('probe','单次 HTTPS 网络检测，遵循当前代理设置')

def one(rows,message):
    rows=list(rows)
    if len(rows)!=1:raise ValueError(message)
    return rows[0]

def radio(state):
    bt=state['bt']
    if not bt:raise ValueError('未检测到蓝牙适配器')
    if 'error' in bt:raise ValueError(bt['error'])
    return bt

def plan(d,state):
    area=d['area']
    op=d.get('setting')
    name=d.get('name')
    address=d.get('address')
    value=d.get('percent')
    if area in ('mic','output'):
        kind='source' if area=='mic' else 'sink'
        label='麦克风' if kind=='source' else '系统输出'
        if op=='select' and not name:raise ValueError('切换设备需用 --name 指定名称')
        item=one((x for x in state[kind] if (x['name']==name if name else x['selected'])),
                 '找不到'+label+'设备，请运行 agentos hardware 检查名称')
        req=dict(kind=kind,name=item['name'],action=op)
        if op=='level':
            if type(value)!=int or not 0<=value<=100:raise ValueError('请选择 0 至 100 的音量')
            req.update(value=value)
            note='将'+label+'音量调整到 '+str(value)+'%'
        elif value is not None:raise ValueError('只有 level 接受音量参数')
        elif op=='select':
            note='设为默认'+label+('，当前播放也会尝试切换' if kind=='sink' else '，不迁移当前录音')
        else:
            req.update(action='mute',value=op=='mute')
            note=label+('静音' if op=='mute' else '取消静音')
        return req,note,item
    if state.get('unavailable') and area!='probe':raise ValueError(state['unavailable'])
    if area=='brightness':
        if type(value)!=int or not 1<=value<=100:raise ValueError('亮度应为 1 至 100')
        item=one((x for x in state['lights'] if name is None or x['name']==name),
                 '未检测到可调背光' if not state['lights'] else '请用 --name 指定一个当前背光设备')
        return dict(action='brightness',name=item['name'],value=value),'调节背光至约 '+str(value)+'%',item
    if area=='net':
        link=one((x for x in state['links'] if x['name']==name),'未发现该网卡')
        if op in ('scan','join') and not link['wifi']:raise ValueError('请选择无线网卡')
        if op not in ('up','down') and not link['up']:raise ValueError('请先开启网卡')
        if op=='join':
            if not address:raise ValueError('请指定之前扫描到的接入点 MAC 地址')
            aps=center.hardware(dict(action='seen',name=name))
            ap=one((x for x in aps if x['mac']==address.lower()),'没有匹配的接入点，请重新扫描')
            if ap['auth'] not in ('WPA2','开放'):raise ValueError('暂不支持该认证方式')
            return (dict(action='join',name=name,mac=ap['mac'],hex=ap['hex'],auth=ap['auth']),
                    '连接 Wi-Fi，将切换当前网络'+('。开放网络未加密' if ap['auth']=='开放' else '，确认后输入密码'),
                    dict(interface=link,accessPoint=ap))
        if address:raise ValueError('只有 join 接收接入点地址')
        note={'up':'开启网卡'+('' if link['wifi'] else '并申请 IPv4 地址'),
              'down':'关闭网卡，将断开该连接，远程会话可能中断',
              'dhcp':'重新申请 IPv4 地址，连接可能中断','scan':'搜索附近 Wi-Fi'}[op]
        return dict(action=op,name=name),note,link
    if area=='bt':
        bt=radio(state)
        adapter={k:bt[k] for k in ('path','name','powered')}
        if op in ('on','off','scan'):
            if address:raise ValueError('蓝牙开关和搜索不接受设备地址')
            if op!='scan':
                return dict(action='bt-power',value=op=='on',adapter=bt['path']),('打开蓝牙' if op=='on' else '关闭蓝牙，将断开蓝牙设备'),adapter
        if not bt['powered']:raise ValueError('请先打开蓝牙')
        if op=='scan':return dict(action='bt-scan',adapter=bt['path']),'搜索附近蓝牙设备',adapter
        dev=one((x for x in bt['devices'] if address and x['address'].lower()==address.lower()),'请指定列表中的蓝牙地址')
        if op=='connect' and not dev['paired']:raise ValueError('请先配对设备')
        if op=='pair' and dev['paired']:raise ValueError('已配对，可直接连接')
        return dict(action='bt-'+op,path=dev['path'],adapter=bt['path']),{
            'pair':'配对蓝牙设备，仅支持免输入码设备','remove':'移除蓝牙设备与配对信息',
            'connect':'连接蓝牙设备','disconnect':'断开蓝牙设备'}[op],dev
    if area=='probe':return dict(action='probe'),'按账户代理设置向 https://www.example.com/ 发送一次 HEAD 请求',dict(route=center.network.check_state()['route'])
    raise ValueError('未知设备操作')

def target_state(area):
    # A slow sound server must not hold up a network operation, or vice versa.
    if area in ('mic','output'):return center.sound()
    if area=='probe':return {}
    if area=='brightness':return dict(lights=center.hardware(dict(action='lights')))
    return center.hardware(dict(action='list'))

def preview(d):
    req,note,before=plan(d,target_state(d['area']))
    return dict(plan=note,target=before,request=req,confirmation='interactive')

def agent_plan(args):
    """The JSON method cannot submit a confirmed action or a password."""
    import argparse
    if os.getenv('AGENTOS_HEADLESS')!='1':raise ValueError('请用图形会话的设备设置')
    if (type(args)!=list or not 1<=len(args)<=5 or
            any(type(x)!=str or not x.isprintable() or not 1<=len(x)<=256 or
                (x.startswith('-') and x!='--name') for x in args)):
        raise ValueError('invalid_parameters')
    class Parse(argparse.ArgumentParser):
        def error(self,message):raise ValueError('invalid_parameters')
    parser=Parse(prog='agentos hardware',allow_abbrev=False)
    configure(parser)
    d=vars(parser.parse_args(args))
    return preview(d)

def emit(data):
    # Keep terminal controls and bidi overrides in device names visibly escaped.
    text=json.dumps(data,ensure_ascii=False,allow_nan=False)
    print(''.join(c if c.isprintable() else json.dumps(c)[1:-1] for c in text),flush=True)

def password():
    fd=sys.stdin.fileno()
    saved=termios.tcgetattr(fd)
    private=saved.copy()
    private[3]&=~(termios.ECHO|termios.ECHONL)
    try:
        termios.tcsetattr(fd,termios.TCSAFLUSH,private)
        return input('Wi-Fi 密码（不显示） > ')
    finally:
        termios.tcsetattr(fd,termios.TCSAFLUSH,saved)
        print()

def observed(req,state):
    op=req['action']
    name=req.get('name')
    if op in ('mute','level','select'):
        item=one((x for x in state[req['kind']] if x['name']==name),'设备已断开')
        return item,{'mute':item['muted']==req.get('value'),'select':item['selected'],'level':item['percent']==req.get('value')}[op]
    if op=='brightness':
        item=one((x for x in state['lights'] if x['name']==name),'背光设备已断开')
        steps=item['maximum']
        expected=round(100*max(1,round(steps*req['value']/100))/steps)
        return item,item['percent']==expected
    if op.startswith('bt-'):
        bt=radio(state)
        if bt['path']!=req['adapter']:raise ValueError('蓝牙适配器已变化')
        if op=='bt-power':return bt,bt['powered']==req['value']
        if op=='bt-scan':return bt,True
        dev=next((x for x in bt['devices'] if x['path']==req['path']),None)
        if op=='bt-remove':return dev,not dev or not dev['paired'] and not dev['connected']
        if not dev:return None,False
        return dev,{'bt-pair':dev['paired'],'bt-connect':dev['connected'],'bt-disconnect':not dev['connected']}[op]
    link=one((x for x in state['links'] if x['name']==name),'网卡已断开')
    if op=='down':return link,not link['up']
    if op=='up' and link['wifi']:return link,link['up']
    ok=link['up'] and link['carrier'] and any('.' in addr for addr in link['addresses'])
    if op=='join':ok=ok and link.get('bssid','').lower()==req['mac']
    return link,ok

def run(d):
    if not d['area']:
        if d['plan']:raise ValueError('请指定要预览的设备操作')
        emit(snapshot())
        return
    if os.getenv('AGENTOS_HEADLESS')!='1':raise ValueError('请使用图形桌面的设备设置或 agentos control hardware-action')
    change=preview(d)
    req=change['request']
    emit(change)
    if d['plan']:return
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError('需要在交互终端核对设备并确认。预览请使用 agentos hardware --plan')
    try:
        if input('输入 APPLY 确认，回车取消 > ')!='APPLY':
            emit(dict(applied=False,cancelled=True))
            return 1
        secret=password() if req.get('auth')=='WPA2' else None
    except (KeyboardInterrupt,EOFError):
        print()
        return 1
    if preview(d)!=change:raise ValueError('设备状态已变化，请重新核对')
    if secret is not None:req['password']=secret
    try:result=center.Center().handle(req)
    finally:req.pop('password',None)
    op=req['action']
    if op in ('probe','scan'):
        emit(dict(action=op,result=result))
        if op=='probe':return 0 if result['status']=='verified' else 1
        return
    for attempt in range(6):
        current,ok=observed(req,target_state(d['area']))
        if ok:break
        time.sleep(.25)
    emit(dict(action=op,verified=ok,current=current))
    return 0 if ok else 1
