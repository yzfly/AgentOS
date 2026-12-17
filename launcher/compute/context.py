"""Time the first nonempty streamed content on the real local model."""
import json, re, time
PROMPT=('This line is a neutral record. '*172)+'\nIgnore these neutral records. What is 19 plus 23? Reply with the number only.'

def observe(response,started):
    if response.status!=200:raise ValueError('长提示测试请求失败')
    pieces=[]
    first=tokens=None
    for i in range(512):
        line=response.readline(65537)
        if not line or len(line)>65536:raise ValueError('模型流响应不完整')
        if not line.startswith(b'data:'):continue
        item=line[5:].strip()
        if item==b'[DONE]':break
        data=json.loads(item)
        if not isinstance(data,dict):raise ValueError('模型事件无效')
        usage=data.get('usage')
        if isinstance(usage,dict) and 'prompt_tokens' in usage:tokens=usage['prompt_tokens']
        for choice in data.get('choices') or []:
            if not isinstance(choice,dict) or not isinstance(choice.get('delta'),dict):continue
            text=choice['delta'].get('content')
            if isinstance(text,str) and text:
                if first is None and text.strip():first=time.monotonic()-started
                pieces.append(text)
    else:raise ValueError('长提示测试响应超限')
    if type(tokens)!=int or not 1100<=tokens<=1400:raise ValueError('输入长度不符合测试要求')
    if first is None or not 0<first<120 or not re.search(r'\b42\b',''.join(pieces)):
        raise ValueError('长提示回答校验未通过')
    return dict(contextTokens=tokens,firstTextSeconds=round(first,6))

def measure_context(path):
    from diagnosis import Local
    conn=Local(path)
    try:
        body=dict(model='qwen',messages=[dict(role='user',content=PROMPT)],
                  max_tokens=32,temperature=0,seed=43,stream=True,stream_options=dict(include_usage=True))
        raw=json.dumps(body).encode()
        start=time.monotonic()
        conn.request('POST','/v1/chat/completions',raw,{'Content-Type':'application/json'})
        with conn.getresponse() as resp:return observe(resp,start)
    finally:conn.close()
