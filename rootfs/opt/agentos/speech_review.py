"""Lossless local alignment of two transcripts. No model, storage or text normalization."""
from difflib import SequenceMatcher
import json
import re
import unicodedata

# Keep quantities and Latin words indivisible. Avoid assembling a new price from digits of two prices.
_UNIT=r'(?:公斤|千克|公里|分钟|小时|万元|元|块|角|分|秒|点|时|月|日|年|号|次|张|份|个|[%％])'
_PART=re.compile(r'(?:百分之)?[+−-]?(?:\d+(?:[.,:：/．-]\d+)*|[零〇一二两兩三四五六七八九十百千万萬亿億]+(?:点[零一二三四五六七八九]+)?)'+_UNIT+r'?'
                 r"|[A-Za-z]+(?:['’][a-zA-Z]+)*|不要|不用|禁止|取消|别再|别把|不能|不可")
_WARN=re.compile(r'不要|不用|禁止|取消|不能|不可|[不别別未没無无否]|\b(?:no|not|never|don.t)\b',re.I)
_NUMBER=re.compile(r'[\d零〇一二两兩三四五六七八九十百千万萬亿億%％]')

def _tokens(text):
    tokens=[]
    i=0
    while i<len(text):
        m=_PART.match(text,i)
        if m:
            tokens.append(m.group())
            i=m.end()
        else:
            c=text[i]
            if tokens and unicodedata.category(c).startswith('M'):
                tokens[-1]+=c
            else:tokens.append(c)
            i+=1
    return tokens

def align(primary,alternative):
    """Common strings alternate with numbered alternatives. Empty sides represent insertions."""
    if primary==alternative:return dict(count=0,parts=[primary])
    # Stay conservative for complex scripts or very long dictation. Whole versions remain selectable.
    if max(len(primary),len(alternative))>800 or any(
        ord(c)>0xffff or c in '\u200c\u200d' or unicodedata.combining(c)==9 for c in primary+alternative):
        return dict(count=1,parts=[dict(id=1,primary=primary,alternative=alternative)],whole=True)
    a,b=_tokens(primary),_tokens(alternative)
    ops=SequenceMatcher(None,a,b,autojunk=False).get_opcodes()
    parts=[]
    n=0
    for idx,(kind,i,j,k,l) in enumerate(ops):
        first,second=''.join(a[i:j]),''.join(b[k:l])
        if kind=='equal':
            # Join fragments across one shared Han character inside a changed word.
            if (0<idx<len(ops)-1 and len(first)==1 and '\u3400'<=first<='\u9fff'
                    and not _NUMBER.search(first) and not _WARN.search(first)
                    and parts[-1]['primary'].strip()+parts[-1]['alternative'].strip()):
                parts[-1]['primary']+=first
                parts[-1]['alternative']+=first
            else:parts.append(first)
        elif parts and isinstance(parts[-1],dict):
            parts[-1]['primary']+=first
            parts[-1]['alternative']+=second
        else:
            n+=1
            parts.append(dict(id=n,primary=first,alternative=second))
    for part in parts:
        if isinstance(part,str):continue
        texts=(part['primary'],part['alternative'])
        hints=[]
        if any(_WARN.search(v) for v in texts):hints.append('negation')
        if any(_NUMBER.search(v) for v in texts):hints.append('number')
        if hints:part['check']=hints
    return dict(count=n,parts=parts)

def review(raw,choices):
    """Recompute from untrusted input. Never accept executable operations or pre-built fragments."""
    if len(raw)>524288:raise ValueError('核对输入过长')
    try:
        rows=[json.loads(line) for line in raw.decode('utf8').split('\n') if line.strip()]
        if len(rows)==1:
            primary,peer=rows[0],rows[0]['comparison']
        elif len(rows)==2 and rows[0]['event']=='primary' and rows[1]['event']=='comparison':
            primary,peer=rows
        else:raise ValueError
        a,b=primary['text'],peer['text']
        if not all(isinstance(s,str) and s.strip() and len(s)<=16000 and s.encode('utf8') for s in (a,b)):
            raise ValueError
    except (ValueError,KeyError,TypeError,RecursionError):
        raise ValueError('请提供一次完整的听写对照 JSON，或同次输出的两行流式结果') from None
    report=align(a,b)
    if any(x<1 or x>report['count'] for x in choices) or len(set(choices))!=len(choices):
        raise ValueError('请核对差异编号，每个编号只能选择一次')
    use=set(choices)
    text=''.join(p if isinstance(p,str) else p['alternative' if p['id'] in use else 'primary'] for p in report['parts'])
    return dict(draft=text,use=sorted(use),review=report)
