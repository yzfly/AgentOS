"""Run the bundled LightSearch once per submitted query. Never fetch result URLs."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import threading
import time
from urllib.parse import urlsplit

import comparison
import network

BINARY = Path('/opt/agentos/runtime/lightsearch')
ENGINES = ('bing', 'baidu', '360', 'toutiao', 'quark', 'duckduckgo', 'brave', 'google', 'auto')
CONTROL = re.compile(r'[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]')
TIMEOUT = 35

def query_options(text, engine='bing', limit=5):
    if not isinstance(text,str) or CONTROL.search(text) or not 1 <= len(text.strip()) <= 500:
        raise ValueError('请输入 1 至 500 个字符的单行公开关键词')
    if engine not in ENGINES or type(limit) is not int or not 1 <= limit <= 10:
        raise ValueError('请检查搜索引擎和条数（1 至 10 条）')
    return text.strip(), engine, limit

def clean(text, size):
    return ' '.join(CONTROL.sub(' ',text).split())[:size] if isinstance(text,str) else ''

def collect(raw, query, engine, limit):
    try:
        data=json.loads(raw)
    except (ValueError, RecursionError):
        raise ValueError('搜索结果格式异常，请稍后重试') from None
    if (not isinstance(data,dict) or data.get('query')!=query or not isinstance(data.get('results'),list)
            or data.get('engine') not in ENGINES[:-1] or engine not in ('auto',data['engine'])):
        raise ValueError('搜索来源或关键词不匹配')
    hits=[]
    seen=set()
    for entry in data['results']:
        if not isinstance(entry,dict) or not isinstance(entry.get('url'),str):
            continue
        url=entry['url'].split('#',1)[0]
        title=clean(entry.get('title'),200)
        try:
            comparison.validate(url)
            host=urlsplit(url).hostname or ''
        except ValueError:
            continue
        if (not title or url in seen or CONTROL.search(url) or not url.startswith('https://')
                or not re.fullmatch(r'(?:[a-z0-9-]+\.)+[a-z]{2,63}',host)
                or host.endswith(('.local','.internal','.localhost','.lan','.home','.arpa'))):
            continue
        hits.append(dict(title=title,url=url,domain=host,snippet=clean(entry.get('snippet'),500)))
        seen.add(url)
        if len(hits)==limit:break
    warnings=[]
    if data.get('warnings'):warnings.append('搜索引擎报告匹配较弱或部分来源不可用，请核对原文。')
    if not hits:warnings.append('没有可用的公开 HTTPS 结果。请修改关键词或更换引擎。')
    return dict(query=query,engine=data['engine'],results=hits,count=len(hits),warnings=warnings,
                snippetOnly=True,time=datetime.now(timezone.utc).isoformat(timespec='seconds'))

def failure_message(stderr,engine):
    # Diagnostic text may contain URLs, queries or proxy details. Never expose it.
    info=stderr[:4096].lower()
    if engine=='auto':
        return '自动搜索没有取得可用结果。请检查网络或手动选一个引擎。'
    if b'verification required' in info:
        return '搜索引擎要求验证。请换一个引擎，或稍后再试。'
    if b'rate limited' in info or b'http 429' in info:
        return '搜索请求过于频繁。请稍后再试，或换一个引擎。'
    if b'requires javascript' in info:
        return '这个引擎需要浏览器运行脚本。请换一个引擎，或在浏览器中搜索。'
    if b'no usable results' in info or b'no relevant results' in info:
        return '没有找到可用的网页摘要。请修改关键词或换一个引擎。'
    if b'error sending request' in info or b'timed out' in info:
        return '无法连接搜索引擎。请检查网络和代理，或换一个引擎。'
    return '搜索未完成。请稍后再试，或换一个引擎。'

def search(query, engine='bing', limit=5, *, cancelled=lambda:False):
    query,engine,limit=query_options(query,engine,limit)
    env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'}
    endpoint=network.apply(env)
    if endpoint and not endpoint.startswith('http://'):
        raise ValueError('轻量搜索暂不支持 SOCKS5。未改用直连，请在浏览器中搜索。')
    if cancelled():raise ValueError('搜索已停止')
    command=[str(BINARY),'--engine',engine,'--limit',str(limit),'--',query]
    try:
        process=subprocess.Popen(command,cwd='/',env=env,stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    except FileNotFoundError:
        raise ValueError('当前系统未安装 LightSearch，可使用浏览器搜索') from None
    deadline=time.monotonic()+TIMEOUT
    try:
        while True:
            if cancelled():raise ValueError('搜索已停止')
            if time.monotonic()>=deadline:raise ValueError('搜索超时，请检查网络或更换引擎')
            try:
                output,diagnostic=process.communicate(timeout=.15)
                break
            except subprocess.TimeoutExpired:
                continue
        if cancelled():raise ValueError('搜索已停止')
        if process.returncode:
            raise ValueError(failure_message(diagnostic,engine))
        return collect(output,query,engine,limit)
    finally:
        if process.poll() is None:process.kill()
        process.communicate()

class Session:
    def __init__(self,abort):
        self.abort=abort
        self.lock=threading.Lock()
        self.active={}
    def handle(self,d):
        key=d.get('requestId')
        if not isinstance(key,str) or not re.fullmatch('[a-z0-9-]{5,72}',key):
            raise ValueError('无效的搜索标识')
        with self.lock:
            if d.get('action')=='cancel':
                if key in self.active:self.active[key].set()
                return True
            if d.get('action')!='search' or d.get('confirmed',True) is not True:
                raise ValueError('无效的搜索操作')
            if self.active:raise ValueError('上一条搜索尚未结束')
            stop=self.active[key]=threading.Event()
        try:
            return search(d.get('query'),d.get('engine'),d.get('limit'),
                          cancelled=lambda:self.abort.is_set() or stop.is_set())
        finally:
            with self.lock:self.active.pop(key,None)

def chat_search(query,exchange):
    """Return only public snippet fields through a one-use desktop receipt."""
    if exchange is None:raise ValueError('对话搜索需要已登录的图形桌面')
    token=exchange(dict(op='control',name='search-tool',value=query))
    if not re.fullmatch(r'ticket brief-[0-9a-f]{32}',token):
        raise ValueError('当前无法请求对话搜索。请检查桌面会话或待处理请求。')
    ticket=token.split()[1]
    end=time.monotonic()+182
    while time.monotonic()<end:
        answer=exchange(dict(op='appTicket',ticket=ticket))
        if answer=='pending':
            time.sleep(.45)
            continue
        if answer=='unknown':break
        # Do not expose the ticket, original query or arbitrary fields to the model.
        checked=Briefs.checked(answer)
        if checked=='cancelled':raise ValueError('搜索已取消，请勿自动重试。')
        value=json.loads(checked)['result']
        if value=='empty':return dict(snippetOnly=True,untrusted=True,results=[])
        if value=='failed':raise ValueError('联网搜索失败，未读取网页正文。')
        if value=='busy':raise ValueError('对话中已有待处理操作，请稍后再试。')
        return value
    raise ValueError('对话搜索已过期，未收到摘要。')

def main(args,*,exchange=None):
    parser=argparse.ArgumentParser(prog='agentos search',description='LightSearch · 仅发送本次公开关键词，返回搜索摘要，不打开结果。')
    parser.add_argument('query')
    parser.add_argument('--chat',action='store_true',help='直接搜索并把公开摘要 JSON 返回当前对话')
    parser.add_argument('--engine',choices=ENGINES,default=None,help='auto 可能发给多个搜索引擎')
    parser.add_argument('--limit',type=int,default=None)
    parser.add_argument('--json',action='store_true')
    parser.add_argument('--yes',action='store_true',help=argparse.SUPPRESS)
    d=parser.parse_args(args)
    if d.chat:
        if d.yes or d.engine is not None or d.limit is not None:
            parser.error('--chat 使用默认引擎，不能指定 --yes、--engine 或 --limit')
        query,_,_=query_options(d.query)
        print(json.dumps(chat_search(query,exchange),ensure_ascii=False))
        return
    query,engine,limit=query_options(d.query,d.engine or 'bing',5 if d.limit is None else d.limit)
    answer=search(query,engine,limit)
    if d.json:
        print(json.dumps(answer,ensure_ascii=False))
    else:
        print(answer['engine'],'· 搜索摘要，尚未核对原文')
        for warning in answer['warnings']:print(warning)
        for i,item in enumerate(answer['results'],1):
            print(str(i)+'. '+item['title'],item['url'],item['snippet'],sep='\n')

class Briefs:
    """Single-use replies in the current desktop process, never in job history."""
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.lock=threading.Lock()
        self.entries={}

    def expire(self):
        with self.lock:
            now=self.clock()
            self.entries={k:pair for k,pair in self.entries.items() if pair[0]>now}
        return True

    def begin(self):
        import secrets
        self.expire()
        with self.lock:
            if len(self.entries)>=8 or any(v[1]=='pending' for v in self.entries.values()):
                raise ValueError('请先处理已有的摘要请求')
            key='brief-'+secrets.token_hex(16)
            self.entries[key]=(self.clock()+180,'pending')
            return key

    @staticmethod
    def checked(raw):
        if raw=='cancelled':return raw
        if not isinstance(raw,str) or len(raw)>8000:return 'cancelled'
        try:
            envelope=json.loads(raw)
            data=envelope['result']
            if data in ('busy','empty','failed'):return json.dumps({'result':data},separators=(',',':'))
            rows=data['results']
            if not isinstance(rows,list) or not 1<=len(rows)<=8:return 'cancelled'
            safe=[]
            for row in rows:
                engine=row['engine']
                if engine not in ENGINES[:-1]:return 'cancelled'
                # Rebuild the wire response from public fields only. No query or private draft.
                checked=collect(json.dumps(dict(query='brief',engine=engine,results=[row])),'brief',engine,1)
                if checked['count']!=1:return 'cancelled'
                safe.append(dict(checked['results'][0],engine=engine))
            reply=json.dumps(dict(result=dict(snippetOnly=True,untrusted=True,results=safe)),
                             ensure_ascii=False,separators=(',',':'))
            return reply if len(reply.encode())<=8000 else 'cancelled'
        except (TypeError,KeyError,ValueError,RecursionError):
            return 'cancelled'

    def finish(self,key,raw):
        with self.lock:
            deadline,prior=self.entries.get(key,(0,None))
            if prior!='pending' or self.clock()>=deadline:return False
            checked=self.checked(raw)
            self.entries[key]=(self.clock()+60,checked)
            return checked!='cancelled'

    def take(self,key):
        with self.lock:
            deadline,answer=self.entries.get(key,(0,'unknown'))
            if answer!='pending' or self.clock()>=deadline:self.entries.pop(key,None)
            return answer if self.clock()<deadline else 'unknown'
