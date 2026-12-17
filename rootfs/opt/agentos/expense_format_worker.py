"""Induce and evaluate declarative column programs. Runs in an empty mount namespace."""
import itertools
import json
import resource
import sys
from decimal import Decimal, InvalidOperation

LABELS={'date':'日期','item':'类别','vendor':'商户','amount':'金额','currency':'币种','number':'发票号码','note':'备注','index':'行号'}
SEPARATORS=(' · ',' / ',' - ',' — ',' | ','/','-','·','：',': ','_',' ','｜','+','，','、')
DATES=('-', '', '/', '.', '年月日')

def candidates():
    for key in LABELS:
        if key!='date':yield ['get',key]
    for sep in DATES:yield ['date',sep]
    for size in (2,3):
        for fields in itertools.permutations(('item','vendor','note','number','currency'),size):
            for sep in SEPARATORS:yield ['join',sep,*fields]

def render(op,row,index):
    if op[0]=='get':
        return str(index) if op[1]=='index' else row[op[1]]
    if op[0]=='date':
        year,month,day=row['date'].split('-')
        return f'{year}年{month}月{day}日' if op[1]=='年月日' else op[1].join((year,month,day))
    return op[1].join(row[k] for k in op[2:] if row[k])

def explain(op):
    if op[0]=='get':return LABELS[op[1]]
    if op[0]=='date':return '年月日' if op[1]=='年月日' else op[1].join(('YYYY','MM','DD'))
    return op[1].join(LABELS[k] for k in op[2:])

def agrees(op,got,want):
    if op==['get','amount']:
        try:return len(want)<=24 and '_' not in want and Decimal(want)==Decimal(got)
        except InvalidOperation:return False
    return got==want

def compile_columns(job):
    rows=job['examples']
    columns=job['columns']
    expected=job['expected']
    ops=[]
    for i,label in enumerate(columns):
        fits=[]
        saved=job.get('saved')
        if saved and (len(saved)!=len(columns) or saved[i] not in list(candidates())):
            raise ValueError('保存的规则已失效')
        for op in ([saved[i]] if saved else candidates()):
            if op[0]=='join' and any(not r[k] for r in rows[:-1] for k in op[2:]):continue
            if all(agrees(op,render(op,r,j+1),expected[j][i]) for j,r in enumerate(rows[:-1])):
                fits.append(op)
        if len(fits)!=1:
            reason='有多种解释，请让不同字段的值有所区别' if fits else '无法推导，请检查样例和支持的转换'
            raise ValueError('「'+label+'」'+reason)
        op=fits[0]
        hint=job['aliases'][i]
        if hint and not (op==['get',hint] or (hint=='date' and op[0]=='date')):
            raise ValueError('「'+label+'」列名与样例含义不一致')
        ops.append(op)
    if (ops.count(['get','amount'])!=1 or ops.count(['get','currency'])!=1
            or not any(o[0]=='date' for o in ops)
            or not any(o==['get','item'] or (o[0]=='join' and 'item' in o[2:]) for o in ops)):
        raise ValueError('输出须保留日期和类别，金额与币种须各有一列原值')
    # The last pair has not participated in program synthesis.
    sample=[render(o,rows[-1],len(rows)) for o in ops]
    for label,op,got,want in zip(columns,ops,sample,expected[-1],strict=True):
        if not agrees(op,got,want):
            raise ValueError('末行独立验证未通过，请核对「'+label+'」')
    return dict(code=ops,rules=list(map(explain,ops)),result=sample)

def process(job):
    if 'code' not in job:return compile_columns(job)
    ops=job['code']
    allowed=list(candidates())
    if not 4<=len(ops)<=16 or any(op not in allowed for op in ops) or len(job['rows'])>300:
        raise ValueError('转换规则无效')
    return [[render(op,row,i) for op in ops] for i,row in enumerate(job['rows'],1)]

if __name__=='__main__':
    resource.setrlimit(resource.RLIMIT_CPU,(3,3))
    resource.setrlimit(resource.RLIMIT_AS,(112*1024*1024,)*2)
    resource.setrlimit(resource.RLIMIT_FSIZE,(0,0))
    try:print(json.dumps(process(json.load(sys.stdin)),ensure_ascii=False))
    except ValueError as e:print(json.dumps(dict(error=str(e))))
