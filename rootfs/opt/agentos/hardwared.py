"""Root device broker scoped to one login PID namespace. No shell or arbitrary paths."""
from pathlib import Path
import hashlib,ipaddress,json,os,re,secrets,socket,struct,subprocess as sp,sys,time
from gi.repository import Gio,GLib

SYS=Path('/sys/class')
BASE=Path('/run/agentos')
SOCK=BASE/'hardware.sock'
CTRL=BASE/'wifi'
ENV=dict(PATH='/usr/sbin:/usr/bin:/sbin:/bin',LANG='C.UTF-8',HOME='/root')
OPTS=dict(stdin=sp.DEVNULL,stderr=sp.DEVNULL,env=ENV,cwd='/')
def command(*args,timeout=8):
    proc=sp.run(args,stdout=sp.PIPE,timeout=timeout,**OPTS)
    if proc.returncode:raise ValueError('设备未响应，请检查连接或驱动')
    return proc.stdout.decode(errors='replace').strip()
def text(path):
    try:return path.read_text().strip()
    except OSError:return ''
def lights():
    items=[]
    for p in sorted((SYS/'backlight').glob('*')):
        try:
            maximum=int(text(p/'max_brightness'))
            value=int(text(p/'brightness'))
            if maximum>0:items.append(dict(name=p.name,percent=round(100*value/maximum),maximum=maximum))
        except ValueError:pass
    return items
def brightness(name,value):
    item=next((x for x in lights() if x['name']==name),None)
    if not item or type(value)!=int or not 1<=value<=100:raise ValueError('请选择背光设备与 1–100% 的亮度')
    target=SYS/'backlight'/name/'brightness'
    target.write_text(str(max(1,round(value*item['maximum']/100))))
    return lights()

def links():
    items=[]
    for p in sorted((SYS/'net').glob('*')):
        name=p.name
        if not re.fullmatch(r'[a-zA-Z0-9_][\w.-]{0,14}',name) or not (p/'device').exists() or text(p/'type')!='1':continue
        wifi=(p/'wireless').exists() or (p/'phy80211').exists()
        try:up=bool(int(text(p/'flags'),16)&1)
        except ValueError:continue
        addrs=[]
        try:
            for addr in re.findall(r'\binet6? ([a-fA-F0-9.:]+)/',command('ip','addr','show','dev',name)):
                if not ipaddress.ip_address(addr).is_link_local:addrs.append(addr)
        except ValueError:pass
        items.append(dict(name=name,wifi=wifi,up=up,carrier=text(p/'carrier')=='1',addresses=addrs))
    return items

def networks(raw):
    rows=[]
    for line in raw.splitlines()[1:]:
        fields=line.split('\t',4)
        if len(fields)!=5:continue
        mac,frequency,power,flags,ssid=fields
        if not re.fullmatch(r'(?:[0-9a-f]{2}:){5}[0-9a-f]{2}',mac) or not re.fullmatch(r'-?\d+',power):continue
        ssid=re.sub(rb'\\x([0-9a-fA-F]{2})',lambda m:bytes.fromhex(m[1].decode()),ssid.encode())
        if not 1<=len(ssid)<=32 or b'\0' in ssid:continue
        auth='WPA2' if ('WPA2-PSK' in flags or 'RSN-PSK' in flags) else ('开放' if flags in ('[ESS]','[WPS][ESS]') else '暂不支持')
        rows.append(dict(mac=mac,ssid=ssid.decode(errors='replace'),hex=ssid.hex(),auth=auth,db=int(power)))
    return sorted(rows,key=lambda x:-x['db'])[:64]

class Wifi:
    def __init__(self):
        self.procs={}
        self.leases={}
        self.seen={}
    def ask(self,name,request):
        address=CTRL/('client-'+secrets.token_hex(6))
        try:
            with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as s:
                s.settimeout(2)
                s.bind(str(address))
                s.connect(str(CTRL/name))
                s.send(request.encode())
                reply=s.recv(65536).decode(errors='replace').rstrip('\n')
                if reply.startswith('FAIL'):raise ValueError('无线网卡拒绝了请求，请稍后重试')
                return reply
        finally:address.unlink(missing_ok=True)
    def status(self,name):
        if name not in self.procs:return {}
        try:return dict(line.split('=',1) for line in self.ask(name,'STATUS').splitlines() if '=' in line)
        except (OSError,ValueError):return {}
    def prepare(self,name):
        if name in self.procs and self.procs[name].poll() is None:return
        CTRL.mkdir(mode=0o700,exist_ok=True)
        (CTRL/name).unlink(missing_ok=True)
        self.procs[name]=sp.Popen(['wpa_supplicant','-i',name,'-Dnl80211','-C',str(CTRL)],stdout=sp.DEVNULL,**OPTS)
        for _ in range(30):
            if (CTRL/name).exists():return
            time.sleep(.1)
        raise ValueError('无线驱动未就绪，请检查固件和飞行模式')
    def dhcp(self,name):
        prev=self.leases.get(name)
        if prev and prev.poll() is None:
            prev.terminate()
            prev.wait(timeout=3)
        self.leases[name]=sp.Popen(['udhcpc','-f','-i',name,'-t','5','-T','2','-n','-R'],stdout=sp.DEVNULL,**OPTS)
        for _ in range(37):
            time.sleep(.3)
            if any(x['name']==name and any('.' in a for a in x['addresses']) for x in links()):return '已取得 IP 地址'
            if self.leases[name].poll()!=None:break
        raise ValueError('尚未取得 IPv4 地址，请检查路由器后重试')
    def join(self,name,d):
        ap=next((x for x in self.seen.get(name,[]) if x['mac']==d.get('mac') and x['hex']==d.get('hex')),None)
        if not ap or ap['auth']=='暂不支持' or d.get('auth',ap['auth'])!=ap['auth']:raise ValueError('请重新选择支持的 Wi-Fi')
        fields={'ssid':ap['hex'],'bssid':ap['mac'],'key_mgmt':'NONE'}
        if ap['auth']=='WPA2':
            password=d.get('password','').encode()
            if not 8<=len(password)<=63:raise ValueError('WPA2 密码应为 8 到 63 字节')
            fields.update(key_mgmt='WPA-PSK',proto='RSN',psk=hashlib.pbkdf2_hmac('sha1',password,bytes.fromhex(ap['hex']),4096,32).hex())
        old=self.status(name).get('id','')
        idx=self.ask(name,'ADD_NETWORK')
        if not idx.isdecimal():raise ValueError('无法创建连接')
        try:
            for k,v in fields.items():self.ask(name,'SET_NETWORK '+idx+' '+k+' '+v)
            self.ask(name,'SELECT_NETWORK '+idx)
            for _ in range(36):
                time.sleep(.35)
                st=self.status(name)
                if st.get('id')==idx and st.get('wpa_state')=='COMPLETED':break
            else:raise ValueError('无法关联，请检查密码或信号')
        except Exception:
            self.ask(name,'REMOVE_NETWORK '+idx)
            if old.isdecimal():self.ask(name,'SELECT_NETWORK '+old)
            raise
        if old.isdecimal():self.ask(name,'REMOVE_NETWORK '+old)
        return self.dhcp(name)
    def handle(self,d):
        name=d.get('name')
        item=next((x for x in links() if x['name']==name),None)
        if not item:raise ValueError('未发现该网卡')
        action=d['action']
        if action=='down':
            if name in self.leases and self.leases[name].poll() is None:
                self.leases[name].terminate()
                self.leases[name].wait(timeout=3)
            if name in self.procs and self.procs[name].poll() is None:
                self.procs[name].terminate()
                self.procs[name].wait(timeout=3)
            self.seen.pop(name,None)
            command('ip','-4','addr','flush','dev',name)
            command('ip','link','set','dev',name,'down')
            return '网卡已关闭'
        if action=='up':
            command('ip','link','set','dev',name,'up')
            return '无线网卡已开启' if item['wifi'] else self.dhcp(name)
        if not item['up']:raise ValueError('请先开启网卡')
        if action=='dhcp':return self.dhcp(name)
        if not item['wifi']:raise ValueError('请选择无线网卡')
        if action=='seen':return self.seen.get(name,[])
        if action=='scan':
            self.prepare(name)
            if self.status(name).get('wpa_state')!='SCANNING':self.ask(name,'SCAN')
            for _ in range(28):
                time.sleep(.4)
                self.seen[name]=networks(self.ask(name,'SCAN_RESULTS'))
                if self.seen[name] and self.status(name).get('wpa_state')!='SCANNING':break
            return self.seen[name]
        if action=='join':return self.join(name,d)
        raise ValueError('未知网络操作')

def bus(path,interface,method,params=None,timeout=3000):
    conn=Gio.bus_get_sync(Gio.BusType.SYSTEM,None)
    return conn.call_sync('org.bluez',path,interface,method,params,None,Gio.DBusCallFlags.NONE,timeout,None).unpack()
def bluetooth():
    if not any((SYS/'bluetooth').glob('hci[0-9]*')):return None
    objects=bus('/','org.freedesktop.DBus.ObjectManager','GetManagedObjects')[0]
    for path,interfaces in sorted(objects.items()):
        if 'org.bluez.Adapter1' not in interfaces:continue
        adapter=interfaces['org.bluez.Adapter1']
        devices=[]
        for key,values in objects.items():
            dev=values.get('org.bluez.Device1')
            if not dev or dev['Adapter']!=path:continue
            devices.append(dict(path=key,address=dev['Address'],name=dev.get('Alias') or dev['Address'],
                    paired=dev.get('Paired',False),connected=dev.get('Connected',False)))
        devices.sort(key=lambda x:(not x['connected'],not x['paired'],x['name']))
        return dict(path=path,powered=adapter['Powered'],name=adapter['Alias'],devices=devices[:64])
def pair_device(adapter,target):
    """Use the chosen BlueZ object, with an agent scoped to this one Pair call."""
    conn=Gio.bus_get_sync(Gio.BusType.SYSTEM,None)
    here='/org/agentos/pair'
    agent='org.bluez.AgentManager1'
    info=Gio.DBusNodeInfo.new_for_xml("""<node><interface name="org.bluez.Agent1">
        <method name="Release"/><method name="Cancel"/>
        <method name="RequestAuthorization"><arg type="o" direction="in"/></method>
        <method name="AuthorizeService"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
    </interface></node>""")
    def dispatch(connection,sender,path,interface,method,params,invocation):
        args=params.unpack()
        if method in ('Release','Cancel') or (args and args[0]==target and method in ('RequestAuthorization','AuthorizeService')):
            invocation.return_value(GLib.Variant('()',()))
        else:invocation.return_dbus_error('org.bluez.Error.Rejected','Device not authorized')
    registered=discovering=False
    loop=GLib.MainLoop()
    result=[]
    def done(connection,reply,*args):
        try:result.append(connection.call_finish(reply))
        except GLib.Error:pass
        finally:loop.quit()
    obj=conn.register_object(here,info.interfaces[0],dispatch,None,None)
    try:
        bus('/org/bluez',agent,'RegisterAgent',GLib.Variant('(os)',(here,'NoInputNoOutput')))
        registered=True
        # LE devices may stop advertising between the scan and user confirmation.
        bus(adapter,'org.bluez.Adapter1','StartDiscovery')
        discovering=True
        conn.call('org.bluez',target,'org.bluez.Device1','Pair',None,None,Gio.DBusCallFlags.NONE,22000,None,done,None)
        loop.run()
        if not result:
            try:bus(target,'org.bluez.Device1','CancelPairing',timeout=1000)
            except GLib.Error:pass
    finally:
        if discovering:
            try:bus(adapter,'org.bluez.Adapter1','StopDiscovery',timeout=1000)
            except GLib.Error:pass
        if registered:
            try:bus('/org/bluez',agent,'UnregisterAgent',GLib.Variant('(o)',(here,)),timeout=1000)
            except GLib.Error:pass
        conn.unregister_object(obj)

def bt_action(d):
    adapter=bluetooth()
    if not adapter:raise ValueError('未检测到蓝牙适配器')
    path=adapter['path']
    if d.get('adapter',path)!=path:raise ValueError('蓝牙适配器已变化')
    action=d['action']
    if action=='bt-power' and type(d.get('value')) is bool:
        bus(path,'org.freedesktop.DBus.Properties','Set',GLib.Variant('(ssv)',('org.bluez.Adapter1','Powered',GLib.Variant('b',d['value']))))
        return '已更新蓝牙开关'
    if not adapter['powered']:raise ValueError('请先打开蓝牙')
    if action=='bt-scan':
        conn=Gio.bus_get_sync(Gio.BusType.SYSTEM,None)
        bus(path,'org.bluez.Adapter1','StartDiscovery')
        try:time.sleep(6)
        finally:bus(path,'org.bluez.Adapter1','StopDiscovery')
        return '搜索结束'
    device=next((x for x in adapter['devices'] if x['path']==d.get('path')),None)
    if not device:raise ValueError('设备已离开，请重新搜索')
    if action=='bt-remove':
        bus(path,'org.bluez.Adapter1','RemoveDevice',GLib.Variant('(o)',(device['path'],)))
        return '已移除设备'
    if action=='bt-pair' and not device['paired']:
        if not re.fullmatch(r'(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}',device['address']):raise ValueError('地址不可用')
        pair_device(path,device['path'])
        if not any(x['path']==device['path'] and x['paired'] for x in (bluetooth() or {}).get('devices',[])):
            raise ValueError('配对未完成，暂不支持需要输入配对码的设备')
        return '已配对'
    if action in ('bt-connect','bt-disconnect') and (device['paired'] or action=='bt-disconnect'):
        bus(device['path'],'org.bluez.Device1','Connect' if action=='bt-connect' else 'Disconnect',timeout=20000)
        return '已请求连接' if action=='bt-connect' else '已请求断开'
    raise ValueError('请检查设备的配对状态')

def handle(wifi,d):
    action=d['action']
    if action=='list':
        try:bt=bluetooth()
        except GLib.Error:bt={'error':'蓝牙服务未就绪，请检查固件或重新登录'}
        rows=links()
        for link in rows:
            if link['wifi']:
                state=wifi.status(link['name'])
                link.update(ssid=state.get('ssid',''),bssid=state.get('bssid',''))
        return dict(lights=lights(),links=rows,bt=bt)
    if action=='lights':return lights()
    if action=='brightness':return brightness(d.get('name'),d.get('value'))
    if action.startswith('bt-'):return bt_action(d)
    if action in ('up','down','dhcp','scan','seen','join'):return wifi.handle(d)
    raise ValueError('不支持此操作')

def serve(uid):
    if os.geteuid()!=0 or not 1000<=uid<60000:raise ValueError('无活动账户')
    os.umask(0o077)
    SOCK.unlink(missing_ok=True)
    wifi=Wifi()
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(str(SOCK))
        SOCK.chmod(0o600)
        os.chown(SOCK,uid,-1)
        server.listen(4)
        print('AgentOS | device service ready',flush=True)
        while True:
            conn,_=server.accept()
            with conn:
                if struct.unpack('3i',conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1]!=uid:continue
                conn.settimeout(2)
                try:
                    request=json.loads(conn.makefile('rb').readline(2048))
                    answer=dict(data=handle(wifi,request))
                except ValueError as e:
                    answer={'error':str(e) if type(e) is ValueError and str(e)[:1] and '\u4e00'<=str(e)[0]<='\u9fff' else '设备参数错误'}
                except Exception:answer={'error':'操作未完成，请检查驱动、设备状态或连接后重试'}
                try:conn.sendall(json.dumps(answer,ensure_ascii=False).encode()+b'\n')
                except OSError:pass

if __name__=='__main__':serve(int(sys.argv[1]))
