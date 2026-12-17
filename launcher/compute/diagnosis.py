"""Exercise the real engine on a private Unix socket. No user prompts or model text are logged."""
import asyncio
import http.client
import json
from pathlib import Path
import re
import socket
import tempfile
import time

import accelerator as gpu
import quickchat
from profiles import profile


class Local(http.client.HTTPConnection):
    def __init__(self,path):
        super().__init__('localhost',timeout=120)
        self.path=path

    def connect(self):
        self.sock=socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(self.path))


def query(path,prompt,limit):
    body=dict(model='qwen',messages=[dict(role='user',content=prompt)],
              max_tokens=limit,temperature=0,seed=43)
    conn=Local(path)
    try:
        conn.request('POST','/v1/chat/completions',json.dumps(body),{'Content-Type':'application/json'})
        response=conn.getresponse()
        if response.status!=200:raise ValueError('模型响应异常')
        result=json.loads(response.read(262144))
        return result['choices'][0]['message']['content'],result
    finally:conn.close()


def measure(model,plan,context=False):
    started=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='agentos-test-',dir='/tmp') as folder:
        engine=quickchat.Engine(model,Path(folder)/'demo.sock',plan)
        try:
            ready=asyncio.run(asyncio.wait_for(engine.prepare(),quickchat.PREPARE_LIMIT))
            if not ready:raise ValueError('未能验证模型加载')
            initialized=time.monotonic()
            text,_=query(engine.path,'What is 19 plus 23? Reply with the number only.',16)
            if not re.search(r'\b42\b',text):raise ValueError('问答校验未通过')
            replied=time.monotonic()
            text,result=query(engine.path,'Print the integers from 1 to 100 in order, one per line. Start now.',64)
            rate=float(result['timings']['predicted_per_second'])
            if result['usage']['completion_tokens']!=64 or '10' not in text or not 0<rate<1e6:
                raise ValueError('生成速度采样不足')
            extra={}
            if context:
                from context import measure_context
                extra=measure_context(engine.path)
            return dict(**extra,backend=plan.api,native=bool(plan.module and engine.ev.layers),device=plan.label,layers=engine.ev.layers,
                        availableMiB=plan.free if plan.path else None,
                        readySeconds=round(initialized-started,3),
                        replySeconds=round(replied-initialized,3),
                        sampleTokens=64,tokensPerSecond=round(rate,2))
        finally:gpu.stop(engine.proc)


def run(model,mode,machine,context=False):
    plan,reason=gpu.choose(mode,profile(model).key)
    for candidate in plan.attempts():
        try:
            sample=measure(model,candidate,context)
            break
        except (OSError,ValueError,KeyError,TypeError,IndexError,http.client.HTTPException,asyncio.TimeoutError,asyncio.IncompleteReadError) as error:
            if not candidate.path:raise ValueError('本机 CPU 自检失败，请检查可用内存和运行组件') from error
            reason='原生组件未就绪，已改用通用 CUDA' if candidate.module else '显卡自检失败，请检查驱动、显存与组件'
    satisfied=mode=='auto' or mode==sample['backend']
    result=dict(chatModel=profile(model).name,requested=mode,ok=satisfied,reason=reason,**sample)
    if machine:print(json.dumps(result,ensure_ascii=False,allow_nan=False))
    else:
        if reason:print(reason)
        print('本机模型问答通过 ·',sample['device'],sample['backend'].upper()+(' 原生' if sample.get('native') else ''))
        if sample['layers']:print('GPU 已加载 %d/%d 层'%sample['layers'])
        print('引擎就绪 %.3f 秒 · 问答 %.3f 秒 · 生成 %.2f token/s'%(sample['readySeconds'],sample['replySeconds'],sample['tokensPerSecond']))
        if context:print('输入 %d token · 首段文字 %.3f 秒'%(sample['contextTokens'],sample['firstTextSeconds']))
        if not satisfied:print('指定后端未通过，以上为 CPU 自检结果。')
    return 0 if satisfied else 2

