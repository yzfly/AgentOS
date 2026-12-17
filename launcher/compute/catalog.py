"""Shared downloads. No caller-supplied URL, filename, executable or checksum."""
import http.client, time, urllib.error
import hashlib, json, os, shutil, socket, socketserver, struct, tarfile, tempfile, threading, urllib.request
from pathlib import Path

STORE=Path('/var/lib/agentos/models')
SOCK='/run/agentos/catalog/control'
WHISPER='https://huggingface.co/csukuangfj/sherpa-onnx-whisper-tiny/resolve/65176e2deb88badc814a94058666cadccc29b61c/'
TTS='https://huggingface.co/Shlomo426/Qwen3-TTS-12Hz-0.6B-Base-GGUF/resolve/ac1bee0d893e9ad87a884681c778d1c2acf6d3e1/'
ASSETS={
 'small':[('whisper-small-q5_1.bin','https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-small-q5_1.bin','ae85e4a935d7a567bd102fe55afc16bb595bdb618e11b2fc7591bc08120411bb')],
 'whisper':[
 ('tiny-encoder.int8.onnx',WHISPER+'tiny-encoder.int8.onnx','d24fb083ae3b1041fc24e97971d60e280c9342201fbb67b0ab428a8b4a51a434'),
 ('tiny-decoder.int8.onnx',WHISPER+'tiny-decoder.int8.onnx','d2fece8dd42771f1df975c6c0445770d0c292bf7547c2cae04a6c0cc57540925'),
 ('tiny-tokens.txt',WHISPER+'tiny-tokens.txt','b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126')],
 'qwen':[('qwen.bz2','https://api.github.com/repos/k2-fsa/sherpa-onnx/releases/assets/390698077','393f8a14e2f5fb96746aaab342997a40641001fbd5bf9592a080a8329178ee96')],
 'tts':[('tts.gguf',TTS+'Qwen3-TTS-12Hz-0.6B-Base-Q4_K_M.gguf','005336cee9ef5c586420c720ceb78fcb8101d2b137dd1d423f94ebec3b653c88'),
 ('mmproj.gguf',TTS+'mmproj-Qwen3-TTS-12Hz-0.6B-Base-Q8_0.gguf','4001720173d6167e8b627a2c9545d8106247a0be1892c8823534eb10c312ec1c')],
 'chat':[('chat.gguf','https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/resolve/23749fefcc72300e3a2ad315e1317431b06b590a/Qwen3-0.6B-Q8_0.gguf','9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031')]}
LIMIT={'small':191,'whisper':104,'qwen':880,'tts':765,'chat':640}
ASSETS['chat-4b']=[('chat.gguf','https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/a06e946bb6b655725eafa393f4a9745d460374c9/Qwen3-4B-Instruct-2507-Q4_K_M.gguf','3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597')]
LIMIT['chat-4b']=2500
CHAT_FILES=[["chat35-0.8b","https://huggingface.co/unsloth/Qwen3.5-0.8B-GGUF/resolve/6ab461498e2023f6e3c1baea90a8f0fe38ab64d0/Qwen3.5-0.8B-Q4_K_M.gguf",532517120,"bd258782e35f7f458f8aced1adc053e6e92e89bc735ba3be89d38a06121dc517"],["chat35-2b","https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/f6d5376be1edb4d416d56da11e5397a961aca8ae/Qwen3.5-2B-Q4_K_M.gguf",1280835840,"aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223"],["chat35-4b","https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/resolve/e87f176479d0855a907a41277aca2f8ee7a09523/Qwen3.5-4B-Q4_K_M.gguf",2740937888,"00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4"]]
for key,url,size,sha in CHAT_FILES:
    ASSETS[key]=[('chat.gguf',url,sha)]
    LIMIT[key]=(size+999999)//1000000
status={}
guard=threading.Lock()
def proxy(value):
    from urllib.parse import urlsplit
    import ipaddress,re
    if not value:return ''
    info=urlsplit(value)
    if (info.scheme not in ('http','socks5') or not info.hostname or not info.port or
        info.username is not None or info.path not in ('','/') or info.query or info.fragment or
        not re.fullmatch(r'[A-Za-z0-9.-]+',info.hostname)):
        raise ValueError('请填写 http://主机:端口 或 socks5://主机:端口')
    return f'{info.scheme}://{info.hostname}:{info.port}'

def fetch_asset(opener,key,name,url,sha,target,total):
    # Reopen the original pinned URL on retry, never persist signed redirects.
    for attempt in range(3):
        req=urllib.request.Request(url,headers={'Accept':'application/octet-stream','User-Agent':'AgentOS/0.16'})
        digest=hashlib.sha256()
        size=0
        try:
            with opener.open(req,timeout=60) as response,target.open('xb') as out:
                if not response.url.startswith('https://'):raise ValueError('下载地址不安全')
                expected=getattr(response,'length',None)
                while chunk:=response.read(256*1024):
                    size+=len(chunk)
                    if total+size>LIMIT[key]*1000000:raise ValueError('模型大小异常')
                    digest.update(chunk)
                    out.write(chunk)
                    status[key]=f'正在下载 {(total+size)//1000000} MB'
                if expected is not None and size<expected:
                    raise http.client.IncompleteRead(b'',expected-size)
            status[key]='正在校验'
            if digest.hexdigest()!=sha:raise ValueError('文件校验失败，请重试')
            return total+size
        except (OSError,http.client.HTTPException) as exc:
            target.unlink(missing_ok=True)
            if isinstance(exc,urllib.error.HTTPError):
                exc.close()
                if exc.code not in (408,429,500,502,503,504):
                    raise ValueError(f'下载服务返回 {exc.code}，请检查来源或代理设置') from exc
            elif isinstance(exc,OSError) and exc.errno in (13,28,30):
                raise ValueError('无法写入，请检查模型目录和剩余空间') from exc
            if attempt==2:
                raise ValueError('下载中断，请检查网络或系统代理后重试') from exc
            status[key]=f'正在重试 {attempt+1}/2'
            time.sleep(2**attempt)
    raise RuntimeError('retry limit')

def install(key):
    try:
        if shutil.disk_usage(STORE).free<(LIMIT[key]+(1020 if key=='qwen' else 0)+160)*1000000:
            raise ValueError('磁盘空间不足，请先释放空间')
        with tempfile.TemporaryDirectory(prefix='.install-',dir=STORE) as tmp:
            dest=Path(tmp)/'files'
            dest.mkdir()
            total=0
            shared=STORE/'system-proxy'
            endpoint=shared.read_text().strip() if shared.exists() else ''
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({'https':endpoint} if endpoint.startswith('http://') else {}))
            for name,url,sha in ASSETS[key]:
                target=Path(tmp)/name if key=='qwen' else dest/name
                total=fetch_asset(opener,key,name,url,sha,target,total)
            if key=='qwen':
                status[key]='正在解压'
                files={'conv_frontend.onnx','encoder.int8.onnx','decoder.int8.onnx','tokenizer/merges.txt','tokenizer/vocab.json','tokenizer/tokenizer_config.json'}
                with tarfile.open(target,'r|bz2') as arc:
                    for member in arc:
                        rel=member.name.partition('/')[2]
                        if rel in files and member.isfile():
                            out=dest/rel
                            out.parent.mkdir(exist_ok=True)
                            with out.open('xb') as f:shutil.copyfileobj(arc.extractfile(member),f)
                            files.remove(rel)
                if files:raise ValueError('模型缺少文件')
            (dest/'.ready').touch()
            dest.rename(STORE/key)
            status[key]='已安装'
    except ValueError as e:status[key]='失败 · '+str(e)
    except Exception:status[key]='失败 · 请检查网络和磁盘后重试'
    finally:guard.release()

RUNTIME=Path('/opt/agentos/runtime')
ENGINES={'chat-4b':'llama-server','small':'whisper-gpu','chat':'llama-server','whisper':'asr','qwen':'asr','tts':'llama-tts'}
ENGINES.update({k:'llama-server' for k,*_ in CHAT_FILES})
def supports(key,root):
    binary=root/ENGINES[key]
    return binary.is_file() and os.access(binary,os.X_OK)

def handle(req,uid):
    if not 1000<=uid<60000:raise ValueError('需要个人账户')
    if 'system' in req:
        if uid!=1000:raise ValueError('仅首位用户可设置系统默认代理')
        value=proxy(req['system'])
        if value.startswith('socks5'): raise ValueError('系统默认使用 HTTP 代理，请在个人设置使用 SOCKS5')
        temp=STORE/'.proxy'
        temp.write_text(value)
        temp.replace(STORE/'system-proxy')
    key=req.get('install')
    if key in ASSETS and not supports(key,RUNTIME):raise ValueError('当前系统未配备此模型的运行组件')
    if key=='small' and not (STORE/'whisper'/'.ready').is_file():
        raise ValueError('请先下载 Whisper Tiny，作为显卡不可用时的备用模型')
    if key in ASSETS and not (STORE/key/'.ready').exists():
        if not guard.acquire(False):raise ValueError('已有下载任务，请等待完成')
        status[key]='正在连接'
        threading.Thread(target=install,args=(key,),daemon=True).start()
    return {k:'已安装' if (STORE/k/'.ready').is_file() else status.get(k,'未安装') for k in ASSETS}
class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(3)
        uid=struct.unpack('3i',self.request.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1]
        try:result=handle(json.loads(self.rfile.readline(2048)),uid)
        except ValueError as e: result={'error':str(e)}
        self.wfile.write(json.dumps(result).encode())
def rpc(**kw):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(6);s.connect(SOCK)
        s.sendall(json.dumps(kw).encode()+b'\n')
        result=json.loads(s.makefile('rb').read(8192))
        if 'error' in result:raise ValueError(result['error'])
        return result
if __name__=='__main__':
    os.umask(0o022)
    for tmp in STORE.glob('.install-*'):shutil.rmtree(tmp,ignore_errors=True)
    Path(SOCK).unlink(missing_ok=True)
    with socketserver.UnixStreamServer(SOCK,Handler) as server:
        os.chmod(SOCK,0o666)
        server.serve_forever()
