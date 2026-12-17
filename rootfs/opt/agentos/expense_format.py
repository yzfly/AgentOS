"""Company export by example. The worker receives data only through standard input."""
from contextlib import contextmanager
import unicodedata
import csv, fcntl, io, json, os, platform, secrets, subprocess
from decimal import Decimal
from pathlib import Path
import workspace as ws
import reimburse as ledger

WORKER=Path(__file__).with_name('expense_format_worker.py')
def isolated(job):
    args=['/usr/bin/bwrap','--unshare-all','--new-session','--die-with-parent','--cap-drop','ALL','--clearenv',
          '--setenv','LANG','C.UTF-8','--ro-bind','/usr/lib','/usr/lib','--ro-bind','/lib','/lib']
    if Path('/lib64').is_dir():args+=['--ro-bind','/lib64','/lib64']
    args+=['--ro-bind',str(Path('/usr/bin/python3').resolve()),'/usr/bin/python3',
           '--ro-bind',str(WORKER),'/worker.py','--chdir','/','/usr/bin/python3','-IBS','/worker.py']
    try:
        p=subprocess.run(args,input=json.dumps(job).encode(),capture_output=True,timeout=7,check=True)
        result=json.loads(p.stdout)
    except (OSError,subprocess.SubprocessError,ValueError):
        raise ValueError('隔离验证不可用，未使用公司格式') from None
    if isinstance(result,dict) and 'error' in result:raise ValueError(result['error'])
    return result

def digest(obj):
    return ws.revision(json.dumps(obj,sort_keys=True).encode())

def runtime():
    return digest([1,platform.python_version(),platform.machine(),platform.release(),
                   ws.revision(WORKER.read_bytes()),ws.revision(Path(__file__).read_bytes()),
                   ws.revision(Path(ledger.__file__).read_bytes())])

def parse(name,data):
    if len(data)>ledger.MAX_BYTES:raise ValueError('公司样例过大')
    source=csv.reader(io.StringIO(data.decode('utf-8-sig'),newline=''),strict=True) if name.lower().endswith('.csv') else ledger.xlsx(data)
    try:
        labels=None
        rows=[]
        expected=[]
        for line,cells in enumerate(source,1):
            if line>22 or len(cells)>24:raise ValueError('公司样例最多 20 行、24 列')
            cells=[ledger.clean(v) for v in cells]
            if not any(cells):continue
            if labels is None:
                if '→' not in cells:return None
                at=cells.index('→')
                labels=cells[:at]
                cols=cells[at+1:]
                fields=[ledger.ALIASES.get(k.casefold()) for k in labels]
                if (None in fields or len(fields)!=len(set(fields)) or not {'date','item','currency','amount'}<=set(fields)
                    or not 4<=len(cols)<=16 or len(set(c.casefold() for c in cols))!=len(cols)
                    or any(not c or len(c)>48 or unicodedata.normalize('NFKC',c).lstrip().startswith(('=','@','+','-','→')) or not c.isprintable() for c in cols)):
                    raise ValueError('请在 → 左侧放标准字段，右侧放 4 到 16 个不同的公司列名')
                continue
            if len(cells)!=at+1+len(cols) or cells[at]:
                raise ValueError(f'第 {line} 行列数不符或分隔列未留空')
            r=dict.fromkeys(ledger.FIELDS,'')
            r.update(zip(fields,cells[:at]))
            values,errors=ledger.normalized(r)
            if errors:raise ValueError(f'第 {line} 行请检查'+ '、'.join(errors))
            rows.append(values)
            expected.append(cells[at+1:])
        if labels is None:return None
        if not 4<=len(rows)<=20 or len({tuple(r.values()) for r in rows})!=len(rows):
            raise ValueError('请提供 4 到 20 组不同的脱敏样例，末行用于独立验证')
        return dict(examples=rows,expected=expected,columns=cols,aliases=[ledger.ALIASES.get(c.casefold()) for c in cols])
    except (csv.Error,UnicodeError) as e:raise ValueError('请使用 UTF-8 CSV 或单页 XLSX') from e
    finally:
        if hasattr(source,'close'):source.close()

def store(name,create=False):
    folder=Path.home()
    for part in ('.local','share','agentos','expense-formats'):
        folder=folder/part
        if folder.is_symlink():raise ValueError('请检查个人格式目录')
        if create:folder.mkdir(mode=0o700,exist_ok=True)
    path=folder/(digest(name)+'.json')
    if path.is_symlink():raise ValueError('请检查个人格式文件')
    return path

@contextmanager
def locked(name):
    directory=store(name,True).parent
    fd=os.open(directory,os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX)
        yield
    finally:os.close(fd)

def state(name):
    path=store(name)
    if not path.exists():return dict(active=0,versions=[],enabled=False),''
    if not path.is_file() or path.stat().st_size>131072:raise ValueError('个人格式文件无效')
    raw=path.read_bytes()
    try:
        s=json.loads(raw)
        if type(s['active'])!=int or not 1<=s['active']<=len(s['versions'])<=12 or type(s['enabled'])!=bool:raise ValueError
        for v in s['versions']:
            if not isinstance(v['code'],list) or not all(isinstance(v[k],str) for k in ('sample','runtime')):raise ValueError
    except (TypeError,KeyError,ValueError):raise ValueError('个人格式文件无效') from None
    return s,ws.revision(raw)

def status(name):
    with ledger.location(name):pass
    s,tag=state(name)
    return dict(version=s['active'],enabled=s['enabled'],count=len(s['versions']),tag=tag,
                versions=[v['sample'][:10] for v in s['versions']])

def plan(name,data=None):
    if data is None:data=ledger.read(name)
    try:job=parse(name,data)
    except ValueError:raise
    except Exception as e:raise ValueError('请检查公司样例文件') from e
    sample=ws.revision(data)
    if job is None:
        columns,_=ledger.table(name,data,True)[0]
        return dict(mode='builtin',columns=columns,sample=sample)
    s,tag=state(name)
    current=s['active']
    saved=s['versions'][current-1] if current else None
    env=runtime()
    if saved and saved['sample']==sample:
        job['saved']=saved['code']
        mode='disabled' if not s['enabled'] else 'reuse' if saved['runtime']==env else 'recheck'
        version=current
    else:
        mode='new' if not saved else 'update'
        version=len(s['versions'])+1
    compiled=isolated(job)
    proof=digest([name,sample,compiled['code'],env,tag])
    last=job['examples'][-1]
    return dict(**compiled,mode=mode,version=version,current=current,checks=len(job['examples']),
                sample=sample,proof=proof,runtime=env,columns=job['columns'],expected=job['expected'][-1],
                before=[[ledger.FIELDS[k][0],v] for k,v in last.items() if v])

def manage(d):
    name=d['template']
    with ledger.location(name):pass
    with locked(name):
        s,old=state(name)
        action=d.get('action')
        if action=='export':
            return export_example(d)
        if action=='approve':
            p=plan(name)
            if p['mode']=='builtin' or p['proof']!=d.get('proof'):
                raise ValueError('样例或工具已变化，请重新验证')
            if p['mode']=='reuse':return p
            v=dict(sample=p['sample'],runtime=p['runtime'],code=p['code'])
            if p['version']>12:raise ValueError('已保存 12 版，请先删除不用的工具')
            if p['version']>len(s['versions']):s['versions'].append(v)
            else:s['versions'][p['version']-1]=v
            s.update(active=p['version'],enabled=True)
        else:
            if not old or old!=d.get('tag'):raise ValueError('工具已变化，请重新查看')
            if action=='disable':s['enabled']=False
            elif action=='delete':
                store(name).unlink()
                return status(name)
            elif action=='rollback':
                n=d.get('version')
                if type(n)!=int or not 1<=n<=len(s['versions']) or n==s['active']:raise ValueError('请选择已保存的其他版本')
                s.update(active=n,enabled=False)
            else:raise ValueError('不支持的工具操作')
        s['change']=secrets.token_hex(12)
        ws.atomic(store(name),json.dumps(s).encode(),old or None)
        return status(name)

def project(plan,rows):
    result=isolated(dict(code=plan['code'],rows=rows))
    money=plan['code'].index(['get','amount'])
    currency=plan['code'].index(['get','currency'])
    for source,out in zip(rows,result,strict=True):
        if len(out)!=len(plan['columns']) or out[money]!=source['amount'] or out[currency]!=source['currency']:
            raise ValueError('金额或币种校验失败，未保存')
        out[money]=Decimal(out[money])
        for j,op in enumerate(plan['code']):
            if op==['get','index']:out[j]=int(out[j])
    return result

def terminal(opts):
    import sys
    name=opts['template']
    action=opts['action']
    if action in ('preview','approve','export'):
        info=plan(name)
    else:info=status(name)
    print(json.dumps(info,ensure_ascii=False,indent=2),flush=True)
    if action in ('preview','status'):return 0
    if action=='approve' and info['mode'] in ('builtin','reuse'):return 0
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        raise ValueError('请本人在交互终端确认，未更改工具')
    if action=='rollback' and not opts.get('version'):raise ValueError('请用 --version 指定版本')
    if action=='export':
        if info['mode']!='reuse' or not opts.get('output'):raise ValueError('请启用并指定 --output 新文件.csv')
        print('另存为',json.dumps(opts['output']),file=sys.stderr)
    prompt={'export':'新建含公司列名及虚构样例的 CSV，不含原件、路径或历史记录','approve':'仅本账户保存并启用列规则、版本和摘要，不保存样例行',
            'disable':'停用当前工具','delete':'删除此工具的全部版本','rollback':'回退到所选版本，重新验证并确认后才能使用'}[action]
    print(prompt+'。输入 '+action.upper()+' 确认 > ',end='',flush=True,file=sys.stderr)
    if sys.stdin.readline().strip()!=action.upper():return 1
    print(json.dumps(manage(dict(template=name,action=action,proof=info.get('proof'),tag=info.get('tag'),
                                 version=opts.get('version'),target=opts.get('output')))))
    return 0

def export_example(request):
    name=request['template']
    p=plan(name)
    if p['mode']!='reuse' or p['proof']!=request.get('proof'):
        raise ValueError('格式已变化或未启用，请重新验证')
    examples=[
        ('2025-02-01','轮渡','样例码头','46.20','CNY','D342','上午'),
        ('2025-04-22','公交','样例车站','8.70','USD','B167','中午'),
        ('2025-07-14','展会','样例展厅','137.00','EUR','E208','下午'),
        ('2025-09-03','停车','样例车库','20.80','CNY','P721','晚上'),
    ]
    rows=[dict(zip(ledger.FIELDS,r,strict=True)) for r in examples]
    text=io.StringIO(newline='')
    writer=csv.writer(text)
    writer.writerow([v[0] for v in ledger.FIELDS.values()]+['→']+p['columns'])
    for r,out in zip(examples,project(p,rows),strict=True):writer.writerow([*r,'',*out])
    body=text.getvalue().encode('utf-8-sig')
    if isolated(parse('copy.csv',body))['code']!=p['code']:
        raise ValueError('导出的格式未通过复验')
    if ws.revision(ledger.read(name))!=p['sample']:raise ValueError('格式样例已变化')
    ledger.publish(request.get('target'),body,format_sample=True)
    return dict(target=request['target'],sha256=ws.revision(body))
