"""Read selected local ledgers, recompute all decisions and write a new literal-only workbook."""
from collections import defaultdict
from contextlib import contextmanager
import csv
import datetime as dt
from decimal import Decimal
import hashlib
import io
import json
import receipt_scan
import os
import re
import secrets
import stat
import unicodedata
import zipfile

import workspace as ws

FIELDS = {
    'date': ('日期','发生日期','消费日期','开票日期','交易日期','date'),
    'item': ('类别','报销项目','费用类型','项目','费用类别','事由','category','item'),
    'vendor': ('商户','商家','供应商','收款方','vendor','merchant'),
    'amount': ('金额','报销金额','价税合计','含税金额','消费金额','amount','total'),
    'currency': ('币种','货币','币别','currency'),
    'number': ('发票号码','票号','发票号','单据号','invoice','invoice no','invoice number'),
    'note': ('备注','说明','用途','note','memo'),
}
ALIASES = {label.casefold(): key for key,names in FIELDS.items() for label in names}
CURRENCIES = {'人民币':'CNY','RMB':'CNY','美元':'USD','港币':'HKD','日元':'JPY',
              '欧元':'EUR','英镑':'GBP','新加坡元':'SGD','澳元':'AUD','加元':'CAD'}
SUPPORTED = set(CURRENCIES.values()) | {'CHF','TWD','KRW','THB','INR','NZD'}
MAX_BYTES = 2*1024*1024
MAX_ROWS = 300
MAX_COLS = 24
DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW

@contextmanager
def location(path,output=False,extensions=None):
    suffixes = extensions or (('.xlsx',) if output else ('.xlsx','.csv'))
    if (not isinstance(path,str) or len(path)>512 or not path.lower().endswith(suffixes)
            or re.search(r'[\\\x00-\x1f\x7f]',path)
            or any(not p or p.startswith('.') or p!=p.strip() for p in path.split('/'))):
        raise ValueError('请填写工作目录内的相对路径，导出文件须为 .xlsx')
    parts = path.split('/')
    fd = os.open(ws.ROOT,DIR)
    try:
        try:
            for folder in parts[:-1]:
                next_fd = os.open(folder,DIR,dir_fd=fd)
                os.close(fd)
                fd = next_fd
        except OSError:
            raise ValueError('请选择已有的工作目录，不支持链接') from None
        yield fd,parts[-1]
    finally:
        os.close(fd)

def read(path,extensions=None,limit=MAX_BYTES):
    with location(path,extensions=extensions) as (fd,name):
        try:
            f = os.open(name,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW,dir_fd=fd)
            with os.fdopen(f,'rb') as stream:
                st = os.fstat(f)
                if not stat.S_ISREG(st.st_mode) or st.st_size>limit:
                    raise ValueError(f'请使用 {limit//1024**2} MiB 以内的普通文件')
                data = stream.read(limit+1)
                if os.fstat(f).st_mtime_ns!=st.st_mtime_ns or len(data)!=st.st_size:
                    raise ValueError('读取时文件发生变化，请重试')
                return data
        except OSError:
            raise ValueError('无法读取所选文件，请检查路径，不支持链接') from None

def publish(path,data,*,format_sample=False):
    if format_sample and (not isinstance(path,str) or not path.lower().endswith('.csv')):
        raise ValueError('请填写工作目录下的新 .csv 文件名')
    with location(path,True,('.csv',) if format_sample else None) as (fd,name):
        tmp = '.expense-'+secrets.token_hex(16)
        handle = os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600,dir_fd=fd)
        try:
            with os.fdopen(handle,'wb') as output:
                output.write(data)
                output.flush()
                os.fsync(handle)
            try:
                os.link(tmp,name,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
            except FileExistsError:
                raise ValueError('文件已存在，请另取文件名，原文件未改动') from None
        finally:
            os.unlink(tmp,dir_fd=fd)

def clean(value):
    if not isinstance(value,str) or len(value)>256 or re.search(r'[\x00-\x08\x0b-\x1f\x7f\ufffe\uffff]',value):
        raise ValueError('单元格含无效字符或超过 256 字')
    return value.strip()

def xlsx(data):
    import openpyxl
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if len(archive.filelist)>256 or sum(m.file_size for m in archive.filelist)>8*1024*1024:
            raise ValueError('工作簿过大，请另存单页明细')
        for part in archive.filelist:
            if part.filename.lower().endswith(('.xml','.rels')):
                xml=archive.read(part).upper()
                if b'<!DOCTYPE' in xml or b'<!ENTITY' in xml or b'\x00' in xml:
                    raise ValueError('不支持这种工作簿')
    book=openpyxl.load_workbook(io.BytesIO(data),read_only=True,data_only=False,keep_links=False)
    try:
        if len(book.worksheets)!=1 or book.worksheets[0].sheet_state!='visible':
            raise ValueError('请选择只包含一个可见明细页的工作簿')
        sheet=book.worksheets[0]
        sheet.reset_dimensions()
        fields=None
        for row in sheet.iter_rows():
            cells=[]
            for index,cell in enumerate(row):
                if cell.data_type in ('f','e'):
                    raise ValueError('发现公式或错误单元格，请复制为值后另存')
                value=cell.value
                if fields and index<len(fields) and fields[index]=='number' and type(value) in (int,float):
                    if type(value)!=int or value<0 or value>=10**15:
                        raise ValueError('长票号或小数票号可能失真，请用原始文本重新导入')
                    fmt=cell.number_format
                    if re.fullmatch('0{2,32}',fmt):value=str(value).zfill(len(fmt))
                    elif fmt not in ('General','0'):raise ValueError('票号格式可能失真，请另存为文本')
                if isinstance(value,dt.datetime):value=value.date()
                cells.append('' if value is None else str(value))
            if fields is None and any(c.strip() for c in cells):
                fields=[ALIASES.get(c.strip().casefold()) for c in cells]
            yield cells
    finally:
        book.close()

def table(path,data,template=False):
    try:
        if path.lower().endswith('.csv'):
            source=csv.reader(io.StringIO(data.decode('utf-8-sig'),newline=''),strict=True)
        else:
            source=xlsx(data)
        result=[]
        for line,cells in enumerate(source,1):
            if line>MAX_ROWS+1 or len(cells)>MAX_COLS:
                raise ValueError('请分批处理，每份最多 300 笔、24 列')
            cells=[clean(v) for v in cells]
            if not any(cells):continue
            if not result:
                fields=[ALIASES.get(c.casefold()) for c in cells]
                keys=[key for key in fields if key]
                if len(set(keys))!=len(keys):raise ValueError('表头有重复字段，请核对')
                if template and (None in fields or not {'date','item','amount','currency'}<=set(fields)):
                    raise ValueError('模板需包含日期、类别、金额、币种，且每列都须可映射')
                if not {'item','amount'}<=set(keys):raise ValueError('首行至少需要类别和金额两列')
                result.append((cells,fields))
            else:
                if template:raise ValueError('请选择只有一行表头的空白模板')
                if len(cells)>len(fields):raise ValueError(f'第 {line} 行超出表头范围，请核对')
                cells+=['']*(len(fields)-len(cells))
                result.append((line,cells))
        if not result or (not template and len(result)==1):raise ValueError('未找到有效的表头或明细')
        return result
    except (UnicodeError,csv.Error) as e:
        raise ValueError('请另存为 UTF-8 编码的标准 CSV 文件') from e
    except ValueError:raise
    except Exception as e:
        raise ValueError('文件损坏或格式不支持，请另存为单页 XLSX 或 CSV') from e

def normalized(values):
    problems=[]
    v=values.copy()
    date=re.fullmatch(r'([0-9]{4})[-/.年]([0-9]{1,2})[-/.月]([0-9]{1,2})日?',v['date'])
    try:
        if not date:raise ValueError
        v['date']=dt.date(*map(int,date.groups())).isoformat()
    except ValueError:
        v['date']=''
        problems.append('日期')
    if not v['item']:problems.append('类别')
    code=v['currency'].upper()
    code=CURRENCIES.get(code,code)
    if code not in SUPPORTED:
        code=''
        problems.append('币种')
    v['currency']=code
    amount=unicodedata.normalize('NFKC',v['amount'])
    if re.fullmatch(r'(?:[0-9]{1,9}|[0-9]{1,3}(?:,[0-9]{3}){1,2})(?:\.[0-9]{1,2})?',amount):
        n=Decimal(amount.replace(',',''))
        if n>0 and (code not in ('JPY','KRW') or n==n.to_integral_value()):
            v['amount']=format(n,'.2f')
            return v,problems
    v['amount']=''
    problems.append('金额')
    return v,problems

def snapshot(d):
    path=d.get('path')
    template=d.get('template','')
    if not isinstance(template,str):raise ValueError('请选择表头模板')
    headers=read(template) if template else b''
    if d.get('expectedHeader') and d['expectedHeader']!=ws.revision(headers):
        raise ValueError('保存过的表头已变化，请重新选择并核对新版列名')
    program=None
    if template:
        import expense_format
        p=expense_format.plan(template,headers)
        if p['mode']!='builtin':
            if p['mode']!='reuse':
                raise ValueError('请先验证并启用公司格式，终端可使用 agentos expense-format 样例文件 --action approve')
            if d.get('formatProof',p['proof'])!=p['proof']:raise ValueError('公司格式已变化，请重新验证')
            program={k:p[k] for k in ('columns','code','proof','version','rules')}
    if not program and d.get('formatProof'):raise ValueError('公司格式已变化，请重新验证')
    names=receipt_scan.source_names(d)
    if names:
        path=names[0]
        data=receipt_scan.scan(names,d.get('job',''),options=d,template_hash=ws.revision(headers))
    else:data=read(path)
    digest=hashlib.sha256()
    for item in (path.encode(),data,template.encode(),headers):
        digest.update(hashlib.sha256(item).digest())
    if program:digest.update(program['proof'].encode())
    rev=digest.hexdigest()
    if d.get('revision') is not None and d['revision']!=rev:
        raise ValueError('明细或模板发生变化，请重新读取并核对')
    return data,headers,rev,program

def review(d):
    period=d.get('period','')
    import localtime_config
    today=dt.date.fromisoformat(localtime_config.report()['date'])
    weeks=[(today-dt.timedelta(days=days)).strftime('%G-W%V') for days in (0,7)]
    if period in ('thisWeek','lastWeek'):period=weeks[int(period=='lastWeek')]
    def week(value):
        return dt.date.fromisoformat(value).strftime('%G-W%V')
    if not isinstance(period,str) or (period and not re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2]|W[0-5][0-9])',period)):
        raise ValueError('归属月份或周请用 YYYY-MM 或 YYYY-Www')
    if 'W' in period:
        try:dt.date.fromisocalendar(int(period[:4]),int(period[-2:]),1)
        except ValueError:raise ValueError('归属周无效') from None
    changes=d.get('changes',{})
    if type(changes)!=dict or len(changes)>MAX_ROWS:raise ValueError('请检查明细修改')
    if changes and not d.get('revision'):raise ValueError('更改前需要原始版本')
    data,headers,rev,program=snapshot(dict(d,period=period))
    sourceHash=ws.revision(data)
    if d.get('sourceHash',sourceHash)!=sourceHash:raise ValueError('原始明细发生变化，请重新导入')
    names=receipt_scan.source_names(d)
    if names:
        proofs=json.loads(data)
        fields=list(FIELDS)
        labels=[FIELDS[k][0] for k in fields]
        entries=[(n,[proof['values'].get(k,'') for k in fields]) for n,proof in enumerate(proofs,1)]
    else:
        (labels,fields),*entries=table(d['path'],data)
    if program:
        columns,keys=program['columns'],[]
    elif d.get('template'):
        columns,keys=table(d['template'],headers,True)[0]
    else:
        columns,keys=[v[0] for v in FIELDS.values()],list(FIELDS)
    if set(changes)-{str(line) for line,_ in entries}:raise ValueError('明细行不存在')
    rows=[]
    totals=defaultdict(Decimal)
    numbers={}
    similar={}
    for line,cells in entries:
        patch=changes.get(str(line),{})
        if type(patch)!=dict or set(patch)-set(FIELDS)-{'choice'}:
            raise ValueError('不支持的列')
        choice=patch.get('choice','auto')
        if choice not in ('auto','keep','omit','check'):raise ValueError('未知核对方式')
        raw={key:'' for key in FIELDS}
        raw.update({key:val for key,val in zip(fields,cells) if key})
        edited={k:clean(v) for k,v in patch.items() if k!='choice'}
        values,problems=normalized({**raw,**edited})
        row=dict(line=line,source=cells,raw=raw,value=values,choice=choice,reason='',status='ok')
        rows.append(row)
        if names:
            proof=proofs[line-1]
            row['receipt']={k:v for k,v in proof.items() if k!='values'}
        number=values['number'].casefold()
        match=(values['date'],values['item'].casefold(),values['amount'],values['currency'])
        first=numbers.get(number) if number else None
        near=similar.get(match)
        date=values['date']
        row['week']=week(date) if date else ''
        bucket=row['week'] if 'W' in period else date[:7]
        if names:
            other=first or (near if near and (not number or not near['value']['number']) else None)
            if other:row['similar']=other['line']
            why=(f"与第 {other['line']} 项票号相同" if first else f"与第 {other['line']} 项同日同类同额") if other else ''
            if choice=='check':
                row.update(status='check',reason='版本变化，请对照原件重新确认'+('，'+why if why else ''))
            elif choice=='omit':
                row.update(status='out',reason='手动排除'+('，'+why if why else ''))
            elif period and bucket and bucket!=period:
                row.update(status='out',reason='不在所选周期')
            elif problems:
                reason='请核对'+'、'.join(problems)
                if not proof['values'] and not edited:reason='未识别出完整票据，请补录或排除'
                row.update(status='check',reason=reason+('，'+why if why else ''))
            elif first and values!=first['value']:
                row.update(status='check',reason=why+'，明细有差异')
            elif choice!='keep':
                row.update(status='check',reason=why+'，请核对是否重复' if why else '请对照原件确认')
            else:
                row.update(reason='已对照原件确认'+('，分别计入，'+why if why else ''))
            if row['status']!='out':
                if number:numbers.setdefault(number,row)
                if not problems and (not number or not near):similar[match]=row
        elif choice=='check':
            row.update(status='check',reason='版本变化，请重新核对这一行')
        elif choice=='omit':
            row.update(status='out',reason='手动排除')
        elif period and bucket and bucket!=period:
            row.update(status='out',reason='不在所选周期')
        elif problems:
            row.update(status='check',reason='请核对'+'、'.join(problems))
        elif first:
            row['similar']=first['line']
            if values!=first['value'] or cells!=first['source']:
                row.update(status='check',reason=f"与第 {first['line']} 行票号相同，明细有差异")
            elif choice!='keep':
                row.update(status='out',reason=f"与第 {first['line']} 行发票号和明细相同")
            else:
                row.update(reason=f"已确认与第 {first['line']} 行分别计入")
        elif near and (not number or not near['value']['number']):
            row['similar']=near['line']
            reason=f"与第 {near['line']} 行同日、同类、同额"
            if choice!='keep':row.update(status='check',reason=reason)
            else:row.update(reason='已确认分别计入，'+reason)
        if row['status']=='ok':
            totals[values['currency']]+=Decimal(values['amount'])
            if number:numbers.setdefault(number,row)
            if not number or not near:similar[match]=row
    count=sum(r['status']=='ok' for r in rows)
    pending=sum(r['status']=='check' for r in rows)
    return dict(program=program,templateHash=ws.revision(headers) if headers else '',sourceHash=sourceHash,weeks=weeks,path=names[0] if names else d['path'],template=d.get('template',''),period=period,revision=rev,labels=labels,
                rows=rows,columns=columns,keys=keys,count=count,pending=pending,excluded=len(rows)-count-pending,
                totals={k:format(v,'.2f') for k,v in sorted(totals.items())})

def workbook(r):
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill,Font,Alignment
    from openpyxl.utils import get_column_letter
    book=Workbook()
    ledger=book.active
    ledger.title='报销明细'
    summary=book.create_sheet('分类合计')
    audit=book.create_sheet('核对记录')
    def add(ws,values):
        ws.append(values)
        for cell in ws[ws.max_row]:
            if isinstance(cell.value,str):
                cell.data_type='s'
            if isinstance(cell.value,Decimal):cell.number_format='#,##0.00'
    add(ledger,r['columns'])
    add(summary,['币种','类别','笔数','合计金额'])
    add(audit,['明细文件','原行号','处理','依据','改动','原始字段'])
    projected=None
    if r.get('program'):
        import expense_format
        projected=iter(expense_format.project(r['program'],[row['value'] for row in r['rows'] if row['status']=='ok']))
    groups=defaultdict(list)
    for row in r['rows']:
        v=row['value']
        included=row['status']=='ok'
        if included:
            add(ledger,next(projected) if projected is not None else [Decimal(v[k]) if k=='amount' else v[k] for k in r['keys']])
            groups[v['currency'],v['item']].append(Decimal(v['amount']))
        old,_=normalized(row['raw'])
        changes='\n'.join(f"{FIELDS[k][0]}：{row['raw'][k] or '空'} → {v[k]}" for k in FIELDS if old[k]!=v[k])
        original='\n'.join(f'{label}：{s}' for label,s in zip(r['labels'],row['source']))
        source=r['path']
        if 'receipt' in row:
            proof=row['receipt']
            source=f"{proof['path']} · 第 {proof['page']} 页"
            original+='\nSHA-256 '+proof['sha']
        add(audit,[source,row['line'],'计入' if included else '排除',row['reason'] or '明细有效',changes,original])
    for code,total in r['totals'].items():
        count=0
        for (currency,item),values in sorted(groups.items()):
            if currency==code:
                add(summary,[code,item,len(values),sum(values)])
                count+=len(values)
        add(summary,[code,'本币种合计',count,Decimal(total)])
    for ws in book:
        ws.freeze_panes='A2'
        ws.sheet_view.showGridLines=False
        if ws!=summary:ws.auto_filter.ref=ws.dimensions
        for i,label in enumerate(ws[1],1):
            width=18 if ws!=audit else (26,11,10,38,34,54)[i-1]
            ws.column_dimensions[get_column_letter(i)].width=width
        for i,row in enumerate(ws.rows,1):
            header=i==1
            subtotal=ws==summary and row[1].value=='本币种合计'
            color='2153AF' if header else 'E0EAFF' if subtotal else 'F1F5FC' if i%2==0 else 'FFFFFF'
            ws.row_dimensions[i].height=30 if header else min(400, max(24,17*(row[-1].value.count('\n')+1))) if ws==audit else 24
            for c in row:
                c.font=Font(name='MiSans',bold=header or subtotal,color='FFFFFF' if header else '192A48')
                c.fill=PatternFill('solid',fgColor=color)
                c.alignment=Alignment(vertical='center',wrap_text=ws==audit)
    buffer=io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()

def export(d):
    if not d.get('revision'):raise ValueError('请先核对明细版本')
    if d.get('period') in ('thisWeek','lastWeek'):raise ValueError('请核对具体周次')
    r=review(d)
    if r['pending'] or not r['count']:raise ValueError('请核对待处理的明细，并保留至少一笔')
    body=workbook(r)
    if r.get('program'):
        import expense_format
        with expense_format.locked(r['template']):
            snapshot(d)
            publish(d.get('target'),body)
    else:
        snapshot(d)
        publish(d.get('target'),body)
    return dict(target=d['target'],count=r['count'],totals=r['totals'],sha256=ws.revision(body))

def terminal(options):
    """Interactive terminal approval is separate from the read-only JSON method."""
    import sys
    def plain(s):
        return ''.join(c if c.isprintable() else ' ' for c in s)

    def prompt(text):
        print(text,file=sys.stderr,end='',flush=True)
        return sys.stdin.readline().strip()

    import expense_drafts as drafts
    params={k:options[k] for k in ('period','template')}
    paths=options['path']
    target=options['output']
    interactive=sys.stdin.isatty() and sys.stderr.isatty()
    if target and not interactive:
        raise ValueError('新建报销表需要在交互终端核对，未写入')
    ident=options.get('resume') or options.get('discard')
    saved=None
    if ident is not None or options.get('drafts'):
        if paths or params['period'] or params['template'] or (target and not options.get('resume')):
            raise ValueError('请选择草稿或新明细，不能混用')
        if not interactive:raise ValueError('查看或移除个人核对草稿需要交互终端')
        if options.get('drafts'):
            for item in drafts.listing():
                print(item['id'],plain(item['file']),item['period'] or '全部日期','编辑中' if item['editing'] else '已保存')
            return 0
        state=drafts.read(ident)
        saved=drafts.ref(state)
        params=state['input']
        first=params.get('path') or params['paths'][0]
        if options.get('discard'):
            if prompt(f'仅移除 {plain(first)} 的核对草稿，输入 DELETE 确认 > ')!='DELETE':return 1
            drafts.remove(ident,saved['version'])
            print('已移除核对草稿')
            return 0
        opened=drafts.reopen(saved)
        if 'compare' in opened:
            diff=opened['compare']
            selected=drafts.terminal_compare(diff,plain,prompt)
            if selected is None:return 1
            opened=drafts.transfer(dict(saved,revision=diff['revision'],selected=selected))
            saved=None
        params=opened['input']
        edit=opened['edit']
        if edit and edit['fields']:
            print('第',edit['line'],'项尚未确认。以下字段只会进入本轮核对。')
            for k,v in edit['fields'].items():print(FIELDS[k][0],plain(v))
            if prompt('输入 APPLY 带入修改，回车取消 > ')!='APPLY':return 1
            params['changes'][str(edit['line'])]={**params['changes'].get(str(edit['line']),{}),**edit['fields'],'choice':'auto'}
    else:
        if not paths:raise ValueError('请选择明细、票据或核对草稿')
        if len(paths)==1:params['path']=paths[0]
        else:params['paths']=paths
    changes=params.setdefault('changes',{})
    while True:
        r=review(params)
        params.update(revision=r['revision'],period=r['period'])
        print(plain(f"~/agent/{r['path']}   {r['period'] or '全部日期'}"))
        for row in r['rows']:
            v=row['value']
            if 'receipt' in row:
                proof=row['receipt']
                print(plain(f"{proof['path']} · 第 {proof['page']} 页"))
            if row['choice']=='check':
                v={**v,**changes[str(row['line'])]}
            status={'ok':'计入','check':'核对','out':'排除'}[row['status']]
            print(plain('  '.join([str(row['line']),status,v['date'] or '—',v['item'] or '—',v['vendor'],
                                   v['currency'] or '—',v['amount'] or '—',v['number'],row['reason']])))
        print(f"计入 {r['count']} 笔，待核对 {r['pending']} 笔，排除 {r['excluded']} 笔")
        print('  '.join(f'{k} {v}' for k,v in r['totals'].items()))
        if r['program']:print('公司转换工具 v'+str(r['program']['version'])+' · 样例复验通过')
        print('表头  '+plain(' / '.join(r['columns'])),flush=True)
        if not target and not options.get('resume'):return 0
        cmd=prompt('行号 + show / keep / omit / reset / 字段 值（如 3 amount 37.20） · draft 存草稿 · save 保存 · 回车取消 > ')
        if not cmd or cmd=='quit':return 1
        if cmd=='draft':
            if prompt('仅本账户保存来源路径、修改和核对决定，保留到手动删除。输入 DRAFT 确认 > ')=='DRAFT':
                saved=drafts.checkpoint(dict(input=params,ref=saved))
                print('已保存核对草稿',saved['id'],flush=True)
            continue
        if cmd=='save':
            if not target:
                print('请用 --resume 编号 --output 文件.xlsx 重新打开后导出',file=sys.stderr)
                continue
            if r['pending'] or not r['count']:
                print('请先核对未决行，保留至少一笔',file=sys.stderr)
                continue
            with location(target,True):pass
            if prompt(f'仅新建 ~/agent/{plain(target)}，含原始字段和排除依据，输入 CREATE 确认 > ')!='CREATE':return 1
            result=export(dict(params,target=target))
            print(plain(result['target']),result['sha256'])
            if saved:print('上次保存的核对草稿仍保留，可用 --discard-draft 单独移除')
            return 0
        parts=cmd.split(maxsplit=2)
        row=next((item for item in r['rows'] if str(item['line'])==parts[0]),None)
        if not row or len(parts)<2:
            print('请指定明细行号和操作',file=sys.stderr)
            continue
        line,action=parts[:2]
        if action=='show':
            if 'receipt' in row:print(plain(row['receipt']['text']))
            for title,cell in zip(r['labels'],row['source']):
                print(plain(f'{title}  {cell}'))
        elif action=='reset':changes.pop(line,None)
        elif action in ('keep','omit','auto'):changes.setdefault(line,{})['choice']=action
        elif action in FIELDS and len(parts)==3:
            changes.setdefault(line,{})[action]=clean(parts[2])
        else:
            print('可改字段  '+' '.join(FIELDS),file=sys.stderr)
        params['changes']=changes

def template_setting(op,d):
    """Store only which header to offer and the exact version the user saw."""
    import json
    from pathlib import Path
    folder=Path.home()
    for name in ('.local','share','agentos'):
        folder=folder/name
        if folder.is_symlink():raise ValueError('请检查个人设置目录')
        if op=='expenseRemember':folder.mkdir(mode=0o700,exist_ok=True)
    path=folder/'expense-header.json'
    if path.is_symlink():raise ValueError('请检查表头设置')
    if op=='expenseForget':
        path.unlink(missing_ok=True)
        return True
    if path.exists() and (not path.is_file() or path.stat().st_size>8192):raise ValueError('表头记录无效')
    old=path.read_bytes() if path.exists() else None
    if op=='expenseRecall':
        if old is None:return None
        item=json.loads(old)
        if (type(item)!=dict or set(item)!={'template','hash'} or not isinstance(item['template'],str)
                or not re.fullmatch('[0-9a-f]{64}',str(item['hash']))):
            raise ValueError('表头记录无效')
        return item
    name=d.get('template')
    data=read(name)
    if ws.revision(data)!=d.get('hash'):raise ValueError('表头发生变化，请先重新核对')
    import expense_format
    if expense_format.plan(name,data)['mode'] not in ('builtin','reuse'):
        raise ValueError('请先验证并启用公司格式')
    payload=json.dumps({'template':name,'hash':d['hash']},ensure_ascii=False).encode()
    ws.atomic(path,payload,ws.revision(old) if old is not None else None)
    return True
