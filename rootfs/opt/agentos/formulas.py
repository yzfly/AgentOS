"""Discover, synthesize and validate single-purpose numerical adapters."""
import hashlib,itertools,json,os,platform,re,subprocess as sp,sys
from decimal import Decimal,ROUND_HALF_UP
from pathlib import Path

ABI=1
WORKER=Path(__file__).with_name('formula_worker.py')
ORIGINS={'system':'系统内置','local':'本机 Qwen','agent':'Agent 提交','examples':'样例推导'}
def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def runtime():
    return dict(abi=ABI,python=platform.python_version(),arch=platform.machine(),kernel=platform.release(),
                worker=hashlib.sha256(WORKER.read_bytes()).hexdigest())

def number(value,places=None):
    s=str(value).strip()
    if not re.fullmatch(r'[+-]?[0-9]{1,13}(?:\.[0-9]{1,8})?',s):raise ValueError('需要十进制数字，不能含单位、千位分隔或公式')
    n=Decimal(s)
    if places is not None:
        rounded=n.quantize(Decimal(1).scaleb(-places),rounding=ROUND_HALF_UP)
        if n!=rounded:raise ValueError('样例精度高于输出精度，请提高小数位数')
        n=rounded
    return format(n,'f')

def evaluate(candidates,rows,places):
    if not candidates:return []
    arity=len(rows[0])
    if not 1<=arity<=3 or len(rows)>1024 or not 0<=places<=6 or len(candidates)>500 or len(candidates)*len(rows)>12000:
        raise ValueError('计算量超过单次限制')
    if any(len(r)!=arity for r in rows):raise ValueError('输入列不完整')
    job=dict(arity=arity,rows=[[number(v) for v in row] for row in rows],places=places,candidates=candidates)
    command=['/usr/bin/bwrap','--unshare-all','--new-session','--die-with-parent','--cap-drop','ALL','--clearenv',
             '--setenv','LANG','C.UTF-8','--ro-bind','/usr/lib','/usr/lib','--ro-bind','/lib','/lib']
    if Path('/lib64').is_dir():command+=['--ro-bind','/lib64','/lib64']
    command+=['--ro-bind',str(Path('/usr/bin/python3').resolve()),'/usr/bin/python3',
              '--ro-bind',str(WORKER),'/worker.py','--chdir','/','/usr/bin/python3','-I','-B','-S','/worker.py']
    try:
        result=sp.run(command,input=json.dumps(job).encode(),capture_output=True,timeout=7,check=True)
        out=json.loads(result.stdout)
        if len(out)!=len(candidates):raise ValueError
        return out
    except (OSError,sp.SubprocessError,ValueError):
        raise ValueError('隔离计算不可用，未执行新工具') from None

def infer(arity):
    if arity==1:
        yield 'x'
        for k in (10,100,1000,10000,60,3600,1024,1048576):
            for op in '*/':yield f'x {op} {k}'
    for order in itertools.permutations('xyz'[:arity]):
        if arity==2:
            for op in '+-*/':yield f'{order[0]} {op} {order[1]}'
        elif arity==3:
            x,y,z=order
            for a,b in itertools.product('+-*/',repeat=2):
                yield f'({x} {a} {y}) {b} {z}'
                yield f'{x} {a} ({y} {b} {z})'

def checks(arity):
    return [r[:arity] for r in [('1','2','3'),('12.75','3.6','9.8'),('0.85','19','2'),('237','10.25','8.46'),('19850','17.02','4.3')]]

def local_code(chat,arity,description):
    if chat is None or chat.poll() is not None:return None
    names=' | '.join(json.dumps(n) for n in 'xyz'[:arity])
    grammar='root ::= first (op term)* "\\n"\nfirst ::= '+names+'\nterm ::= first | [0-9]+\nop ::= " + " | " - " | " * " | " / "'
    payload=dict(prompt='Write one Python math expression, no prose. '+description+'\nresult = ',
                 temperature=0,seed=42,stop=['\n'],n_predict=38,grammar=grammar)
    from quickchat import query
    try:
        code=query('/completion',payload,limit=32768)['content'].strip()
        if chat.poll() is None and code:return code
    except (KeyError,TypeError,ValueError,OSError,AttributeError):pass
    return None

def solve(task,history,chat=None,expression=None):
    """Run real rows once a candidate has passed independent known answers."""
    arity=len(task['fields'])
    places=task['places']
    rows=task['rows']
    known=task['known']
    probe=checks(arity)
    def good(values):
        return values is not None and all(Decimal(values[i])==Decimal(expected) for i,expected in known.items())
    def attempt(code,origin,old=None):
        values=evaluate([code],rows+probe,places)[0]
        if not good(values):return
        outputs=values[len(rows):]
        if old is not None and (old['abi']!=ABI or old['check']!=digest(outputs)):return
        return dict(code=code,origin=origin,abi=ABI,check=digest(outputs)),values[:len(rows)]
    if history and expression is None:
        for i,item in enumerate(history):
            result=attempt(item['code'],item['origin'],item)
            if result:
                return (*result,'reuse' if i==0 else 'fallback',False)
        raise ValueError('现有版本未通过复验，未写入文件。请核对样例或明确提交替代公式')
    if len({tuple(map(Decimal,rows[n])) for n in known})<3:
        raise ValueError('请至少提供三组不同的已知结果，用来验证新公式')
    if expression is not None:
        result=attempt(expression,'agent')
        if not result:raise ValueError('提交的公式未通过样例或范围检查，原版本保留')
        return (*result,'update' if history else 'new',False)
    # First try existing arithmetic. A simple built-in needs no model session.
    sample=list(known)[:30]
    def matches(candidates):
        answers=evaluate(candidates,[rows[n] for n in sample]+probe,places)
        groups={}
        for code,values in zip(candidates,answers):
            if values and all(Decimal(values[k])==Decimal(known[i]) for k,i in enumerate(sample)):
                groups.setdefault(tuple(values[len(sample):]),code)
        return list(groups.values())
    basic=matches(['x'] if arity==1 else ['x + y','x - y','x * y','x / y'] if arity==2 else [])
    if len(basic)==1:
        result=attempt(basic[0],'system')
        if result:return (*result,'new',False)
    proposed=local_code(chat,arity,task['prompt'])
    candidates=list(infer(arity))
    if arity==1 and task['kind']=='table':
        for n in sample:
            if Decimal(rows[n][0]):
                ratio=Decimal(known[n])/Decimal(rows[n][0])
                candidates.append('x * '+format(ratio,'.8f'))
                break
    if proposed:candidates.insert(0,proposed)
    options=matches(candidates)
    winner=None
    for code in options:
        origin='local' if code==proposed else 'examples'
        result=attempt(code,origin)
        if result:
            if winner:raise ValueError('有多条公式符合样例，请再补一组能区分算法的样例或提供公式')
            winner=result
    if not winner:raise ValueError('没有通过验证的计算方法。请检查已填行或让助手提交明确的计算公式')
    return (*winner,'new',bool(proposed and winner[0]['origin']!='local'))
