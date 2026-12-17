"""Run one account's isolated Pi client. Only the parent presents and commits a plan."""
import hashlib, struct, http.client, http.server, json, os, socket, socketserver, stat, subprocess, tempfile, time
from pathlib import Path

RUNTIME=Path('/opt/agentos/runtime/lib')
PI_SHA='c1d525f00621ce2708b213726d73a9b24dbfbf3ff931fe7b1d84e00565f5ed16'
ARCHIVE_SHA='00f0db9e93f6ba33deb1bb4d75b4eafede9fa5379b635a908cf967d5b37e366d'
VERSION='0.73.1'
MODEL={'providers':{'agentos':dict(baseUrl='http://127.0.0.1:17823/v1',api='openai-completions',
        apiKey='local-only',models=[dict(id='qwen',name='AgentOS local',contextWindow=8192,maxTokens=384,
        compat=dict(supportsDeveloperRole=False,supportsReasoningEffort=False,supportsStore=False))])}}
PROMPT=('You are Pi, a local AgentOS assistant. Always call agentos_request once with the requested task type. '
        'The tool handles review and human approval. Never claim success without a verified receipt. '
        'Do not repeat a tool. Stop on cancellation or error. After the receipt answer in one sentence.')
TOOLS=('agentos_request',)
KINDS=('comparison','expenses','photos')

ROUTING=('Choose the single requested task. comparison = 比较网页来源、导出比较文档, '
         'expenses = 报销、发票、费用汇总, photos = 按月份整理照片. '
         'If the request is unclear, unsupported or negative, do not use a tool. '
         'Otherwise call agentos_request once with that task. The system will collect inputs and ask permission. '
         'Do not claim success until the receipt is verified. Do not retry.')

def digest(f):
    h=hashlib.sha256()
    for buf in iter(lambda:f.read(1048576),b''):h.update(buf)
    return h.hexdigest()

def command(exe,endpoint,models,kind):
    args=['/usr/bin/bwrap','--unshare-all','--new-session','--die-with-parent','--cap-drop','ALL','--clearenv',
          '--dev','/dev','--proc','/proc','--tmpfs','/tmp','--dir','/home/pi','--dir','/work',
          '--ro-bind',str(RUNTIME),'/lib64','--ro-bind',str(RUNTIME),'/lib/x86_64-linux-gnu',
          '--ro-bind',str(exe),'/pi','--ro-bind',str(exe.parent/'package.json'),'/package.json','--ro-bind',str(endpoint),'/agentos.sock',
          '--ro-bind',str(exe.parent/'theme/dark.json'),'/theme/dark.json','--ro-bind',str(exe.parent/'theme/light.json'),'/theme/light.json',
          '--ro-bind',str(models),'/home/pi/.pi/agent/models.json',
          '--ro-bind',str(Path(__file__).with_name('pi_bridge.mjs')),'/agentos.mjs']
    for key,value in dict(HOME='/home/pi',PATH='/bin',LANG='C.UTF-8',PI_SKIP_VERSION_CHECK='1',PI_OFFLINE='1',
                          PI_CODING_AGENT_DIR='/home/pi/.pi/agent',TERM='dumb').items():
        args+=['--setenv',key,value]
    args+=['--chdir','/work','--','/pi','--no-session','--no-builtin-tools','--no-extensions',
                 '--no-skills','--no-context-files','--no-themes','--no-prompt-templates',
                 '-e','/agentos.mjs','--provider','agentos','--model','qwen','--thinking','off',
                 '--system-prompt']
    if kind=='ask':return args+[ROUTING,'-p']
    return args+[PROMPT,'-p','Call agentos_request now with task '+kind+'.']

class Service(socketserver.UnixStreamServer):
    def get_request(self):
        conn,addr=super().get_request()
        conn.settimeout(5)
        return conn,('local',0)
    def handle_error(self,*args):
        self.failure='Pi 与本地服务通信中断'

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,code,data,kind='application/json'):
        body=data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_POST(self):
        srv=self.server
        try:
            n=int(self.headers.get('Content-Length','-1'))
            if self.headers.get('Transfer-Encoding') or not 0<n<=65536:raise ValueError
            req=json.loads(self.rfile.read(n))
            if not isinstance(req,dict):raise ValueError
            if self.path=='/v1/chat/completions':
                if srv.calls>=5:raise ValueError
                if {t['function']['name'] for t in req['tools']}!=set(TOOLS):raise ValueError
                # The model receives only text and tool messages, never image URLs or runtime options.
                messages=[]
                for msg in req['messages']:
                    if msg['role'] not in ('user','assistant','system','tool'):raise ValueError
                    value=msg.get('content')
                    if isinstance(value,list):
                        if not all(v.get('type')=='text' for v in value):raise ValueError
                        value='\n'.join(v['text'] for v in value)
                    if value is not None and not isinstance(value,str):raise ValueError
                    clean={k:msg[k] for k in ('role','tool_calls','tool_call_id') if k in msg}
                    messages.append(dict(clean,content=value or ''))
                srv.calls+=1
                request=dict(model='qwen',messages=messages,stream=True,max_tokens=128,temperature=0,
                             chat_template_kwargs={'enable_thinking':False})
                if not srv.requested:request.update(tools=req['tools'])
                data=srv.complete(request)
                return self.reply(200,data,'text/event-stream')
            if self.path!='/agentos_request' or not srv.calls or srv.requested:raise ValueError
            if set(req)!={'task'} or req['task'] not in KINDS:raise ValueError
            if srv.kind!='ask' and req['task']!=srv.kind:raise ValueError
            srv.requested=True
            result=srv.action(req['task'])
            return self.reply(200,result)
        except (KeyError,ValueError,AttributeError,TypeError,IndexError,RecursionError):
            self.reply(400,dict(error='invalid_request'))
        except (OSError,http.client.HTTPException):
            srv.failure='本机模型请求未完成，请检查会话与模型'
            self.reply(503,dict(error='model_unavailable'))

def generate(endpoint,request):
    conn=http.client.HTTPConnection('localhost',timeout=100)
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(100)
        sock.connect(str(endpoint))
        if struct.unpack('iII',sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1]!=os.geteuid():raise PermissionError('模型服务账户不匹配')
        conn.sock=sock
        conn.request('POST','/v1/chat/completions',json.dumps(request,ensure_ascii=False).encode(),
                     {'Content-Type':'application/json','Connection':'close'})
        with conn.getresponse() as r:
            data=r.read(524289)
            if r.status!=200 or len(data)>524288 or b'data:' not in data:raise OSError
            return data

def run(exe,kind,action,complete,debug=None,*,intent=None,cancel=None):
    if (kind=='ask')!=(intent is not None):raise ValueError('请核对入口')
    if intent is not None and (not intent.strip() or len(intent.encode())>1200):raise ValueError('请简要描述一项任务')
    with tempfile.TemporaryDirectory(prefix='agentos-pi-',dir='/tmp') as tmp:
        root=Path(tmp)
        models=root/'models'
        models.write_text(json.dumps(MODEL))
        address=root/'bridge'
        with Service(str(address),Handler) as srv:
            srv.complete=complete
            srv.action=action
            srv.failure=None
            srv.calls=0
            srv.kind=kind
            srv.requested=False
            srv.timeout=.15
            cmd=command(exe,address,models,kind)
            with subprocess.Popen(cmd,env={'PATH':'/usr/bin:/bin'},stdin=subprocess.PIPE if intent is not None else subprocess.DEVNULL,
                    stdout=debug if debug else subprocess.DEVNULL,stderr=subprocess.STDOUT,
                    cwd='/',start_new_session=True) as proc:
                deadline=time.monotonic()+360
                try:
                    if intent is not None:
                        proc.stdin.write((intent+'\n').encode())
                        proc.stdin.close()
                    while proc.poll() is None and not srv.failure and time.monotonic()<deadline:
                        if cancel is not None and cancel.is_set():break
                        srv.handle_request()
                finally:
                    if proc.poll() is None:
                        proc.terminate()
                        try:proc.wait(timeout=3)
                        except subprocess.TimeoutExpired:proc.kill()
            if srv.failure:raise ValueError(srv.failure)
            if proc.returncode or not srv.calls:raise ValueError('Pi 未完成会话，请检查本地模型与隔离运行环境')
            return srv.calls
