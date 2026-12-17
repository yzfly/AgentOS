"""Single-use phone transfer to the existing AgentOS virtual disk."""
import base64, hashlib, hmac, ipaddress, os, re, runpy, secrets, select, shutil
import socket, ssl, struct, subprocess as sp, sys, tempfile, time
from pathlib import Path

LIMIT=32*1024*1024+16384
NETS=tuple(map(ipaddress.IPv4Network,('192.168.0.0/16','172.16.0.0/12','10.0.0.0/8')))
def local(ip):
    try:return any(ipaddress.IPv4Address(ip) in n for n in NETS)
    except ValueError:return False

def host(override):
    if override:
        if not local(override):raise ValueError('请指定这台电脑的局域网 IPv4 地址。')
        return override
    lines=sp.check_output(['ip','-o','-4','addr','show','up','scope','global'],text=True)
    addresses=[]
    for line in lines.splitlines():
        fields=line.split()
        if len(fields)>=4 and fields[1].startswith(('en','eth','wl')):
            ip=fields[3].split('/')[0]
            if local(ip):addresses.append(ip)
    if len(addresses)!=1:
        raise ValueError('请显式指定手机可达的本机地址。用法 ./agentos --receive 用户名 局域网IPv4 [--headless]')
    return addresses[0]

def b32(raw):
    return base64.b32encode(raw).decode('ascii').rstrip('=')

def certificate():
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    context.options |= ssl.OP_NO_TICKET
    with tempfile.TemporaryDirectory(dir='/dev/shm',prefix='agentos-pair-') as folder:
        cert,key=Path(folder)/'public.pem',Path(folder)/'pair.key'
        sp.run(['openssl','req','-x509','-newkey','ec','-pkeyopt','ec_paramgen_curve:P-256',
                '-nodes','-days','1','-subj','/CN=AgentOS','-keyout',key,'-out',cert],check=True,
               timeout=12,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
        context.load_cert_chain(cert,key)
        pin=b32(hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).digest())
    return context,pin

def timeout(sock,until,limit):
    left=until-time.monotonic()
    if left<=0:raise TimeoutError()
    sock.settimeout(min(limit,left))

def read(s,n,until):
    data=bytearray()
    while len(data)<n:
        timeout(s,until,8)
        buf=s.recv(min(n-len(data),65536))
        if not buf:raise EOFError()
        data.extend(buf)
    return data

def receive(ip,user,show,seconds=180):
    if not local(ip) or not re.fullmatch('[a-z][a-z0-9_-]{0,23}',user):
        raise ValueError('请检查接收地址和用户名。')
    ctx,pin=certificate()
    token=b32(secrets.token_bytes(16))
    header=b'AOS1'+token.encode()+user.encode().ljust(24,b' ')
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as server:
        server.bind((ip,0))
        server.listen(2)
        port=server.getsockname()[1]
        deadline=time.monotonic()+seconds
        show(f'AOS1:{ip}:{port}:{user.upper()}:{pin}:{token}',user,ip)
        for _ in range(8):
            timeout(server,deadline,seconds)
            peer,addr=server.accept()
            with peer:
                if not local(addr[0]):continue
                try:
                    timeout(peer,deadline,5)
                    with ctx.wrap_socket(peer,server_side=True) as s:
                        if not hmac.compare_digest(read(s,len(header),deadline),header):continue
                        kind,size=struct.unpack('!cI',read(s,5,deadline))
                        if kind not in (b'C',b'R') or not 2<=size<=(65536 if kind==b'C' else LIMIT):continue
                        finish=time.monotonic()+90
                        data=read(s,size,finish)
                        digest=hashlib.sha256(data).digest()
                        if not hmac.compare_digest(read(s,32,finish),digest):continue
                        if kind==b'C' and not data.lstrip().startswith(b'{'):continue
                        if kind==b'R' and not (data.startswith(b'PK\x03\x04') and data[-22:-18]==b'PK\x05\x06'):continue
                        code=f'{secrets.randbelow(1000000):06}'
                        s.sendall(b'OK'+digest+code.encode('ascii'))
                        return kind,data,code
                except (OSError,EOFError,ValueError):
                    continue
    raise ValueError('未收到有效文件，请重新开启接收。')

def present(payload,user,ip):
    print(f'AgentOS  ·  {user}  ·  {ip}  ·  3 分钟内有效',flush=True)
    sp.run(['qrencode','-t','ANSIUTF8','-m','3','-l','L','-o','-'],input=payload.encode('ascii'),check=True,timeout=8)
    print('手机选择「扫码直传」，只扫本机二维码。Ctrl+C 取消。',flush=True)

def authorize(user,kind,size,code):
    title='网页比较草稿' if kind==b'C' else '票据包'
    print(f'已收到{title}，共 {size:,} 字节。只交给 {user}。')
    print('请在 90 秒内输入手机显示的六位确认码，直接回车取消。',flush=True)
    if not select.select([sys.stdin],[],[],90)[0]:return False
    return hmac.compare_digest(code.encode(),sys.stdin.readline(32).strip().encode())

def main(user,override,mode):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError('请在本人可见的交互终端中开启接收。')
    if mode not in ('desktop','--headless'):raise ValueError('无效的启动方式。')
    for tool in ['openssl','qrencode']+([] if override else ['ip']):
        if not shutil.which(tool):raise ValueError('缺少 '+tool+'。仍可用 --compare 或 --receipts 传入文件。')
    ip=host(override)
    os.umask(0o077)
    print('\033[?1049h\033[2J\033[H',end='',flush=True)
    try:kind,data,code=receive(ip,user,present)
    finally:print('\033[?1049l',end='',flush=True)
    if not authorize(user,kind,len(data),code):
        raise ValueError('已取消或确认码不匹配。未启动虚拟机。')
    launch=runpy.run_path(str(Path(__file__).resolve().with_name('handoff.py')))['launch']
    return launch(user,data,mode,kind==b'C')

if __name__=='__main__':
    try:sys.exit(main(*sys.argv[1:]))
    except KeyboardInterrupt:print('\n接收已停止。',file=sys.stderr)
    except TimeoutError:print('二维码已过期，请重新开启接收。',file=sys.stderr)
    except ValueError as exc:print(str(exc),file=sys.stderr)
    except (OSError,sp.SubprocessError):print('接收失败，请检查本机地址、终端和依赖。',file=sys.stderr)
    sys.exit(1)
