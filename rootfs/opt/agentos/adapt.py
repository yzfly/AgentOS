"""Personal numerical tools. Trusted code owns data access, review and publication."""
import csv,io,json,os,re,secrets,tempfile,threading,time
from decimal import Decimal
from pathlib import Path
import formulas as f
import workspace as ws

SENSORS=Path('/sys/class/hwmon')
LIMIT=1024*1024
def sensors():
    found=[]
    for host in sorted(SENSORS.glob('hwmon[0-9]*')):
        if not re.fullmatch('hwmon[0-9]+',host.name):continue
        try:family=host.joinpath('name').read_text().strip()[:36]
        except OSError:continue
        for path in sorted(host.glob('temp*_input')):
            if not re.fullmatch('temp[0-9]+_input',path.name):continue
            channel=path.stem.split('_')[0]
            try:label=path.with_name(channel+'_label').read_text().strip()[:36]
            except OSError:label=channel
            found.append(dict(device=host.name+'.'+channel,family=family,label=label,
                              available=os.access(path,os.R_OK),interface='hwmon.temperature.mC'))
    return found

def sensor(device,read=False):
    meta=next((s for s in sensors() if device==s['device']),None)
    if not meta:raise ValueError('温度接口已断开或不存在')
    if not meta['available']:raise PermissionError('当前账户没有读取此温度接口的权限')
    fields=['毫摄氏度']
    title=meta['family']+' · '+meta['label']
    task=dict(kind='sensor',title=title,fields=fields,places=2,column='温度（℃）',
              interface=[meta['interface'],meta['family'],meta['label'],device.split('.')[1]],
              device=device,rows=[['17500'],['-4250'],['83000'],['0']],
              known={0:'17.50',1:'-4.25',2:'83.00',3:'0.00'},
              prompt='Convert the raw NVMe temperature x from millidegrees Celsius to degrees Celsius. Example: x=17500 gives 17.5.' if meta['family']=='nvme' else 'Convert temperature x from millidegrees Celsius to degrees Celsius.')
    if read:
        host,channel=device.split('.')
        try:value=int((SENSORS/host/(channel+'_input')).read_text())
        except (OSError,ValueError):raise ValueError('温度读取失败，设备可能已断开') from None
        if not -273150<=value<=1000000:raise ValueError('温度测量值超出可用范围')
        task['rows'].append([str(value)])
    return task

def table(path,column,fields=None,places=2):
    if type(places)!=int or not 0<=places<=6:raise ValueError('保留 0 至 6 位小数')
    name=ws.inside(path)
    if name.suffix.lower()!='.csv' or not name.is_file() or name.stat().st_size>LIMIT:
        raise ValueError('请选择工作文件里的 UTF-8 CSV，最大 1 MiB')
    with name.open('rb') as reader:body=reader.read(LIMIT+1)
    if len(body)>LIMIT:raise ValueError('文件过大')
    try:
        data=csv.reader(io.StringIO(body.decode('utf-8-sig'),newline=''),strict=True)
        headers=next(data)
        if not 2<=len(headers)<=40 or len(set(headers))!=len(headers) or any(
            not h.strip() or len(h)>48 or not h.isprintable() for h in headers):raise ValueError('表头必须唯一且完整')
        if column not in headers:raise ValueError('找不到需要补齐的列')
        values=[]
        for line in data:
            if not line:continue
            if len(values)>=1000:raise ValueError('一次最多处理 1000 行')
            if len(line)!=len(headers) or any(len(v)>1024 for v in line):raise ValueError('请检查表格列数和单元格长度')
            values.append(line)
    except (StopIteration,UnicodeError,csv.Error):
        raise ValueError('无法读取表格，请检查编码和逗号分隔符') from None
    if not values:raise ValueError('没有可计算的数据行')
    if fields is None:
        fields=[]
        for pos,key in enumerate(headers):
            if key==column:continue
            try:
                for row in values:f.number(row[pos])
            except ValueError:continue
            fields.append(key)
    if not isinstance(fields,list) or not 1<=len(fields)<=3 or any(h not in headers or h==column for h in fields) or len(set(fields))!=len(fields):
        raise ValueError('请选择一至三个独立的数字输入列')
    selected=[headers.index(h) for h in fields]
    target=headers.index(column)
    rows=[];known={}
    for i,line in enumerate(values):
        try:
            rows.append([f.number(line[j]) for j in selected])
            if line[target].strip():known[i]=f.number(line[target],places)
        except ValueError as error:raise ValueError('第 '+str(i+2)+' 行含有无效数字。'+str(error)) from None
    desc=', '.join(a+' = '+b for a,b in zip('xyz',fields))
    return dict(kind='table',interface='csv-numeric-v1',title=column,fields=fields,places=places,column=column,
                rows=rows,known=known,headers=headers,values=values,path=str(name.relative_to(ws.ROOT)),
                target=target,revision=ws.revision(body),prompt=desc+'. Calculate '+column+'.')

def xlsx(task,result):
    from openpyxl import Workbook,load_workbook
    from openpyxl.styles import Font,PatternFill,Alignment
    from openpyxl.utils import get_column_letter
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    doc=Workbook()
    sheet=doc.active
    sheet.title='计算结果'
    target=task['target']
    sheet.freeze_panes='A2'
    sheet.sheet_view.showGridLines=False
    n=task['places']
    fmt='#,##0'+('.'+'0'*n if n else '')
    for i,row in enumerate([task['headers'],*task['values']],1):
        for j,value in enumerate(row):
            cell=sheet.cell(i,j+1)
            generated=i>1 and j==target and i-2 not in task['known']
            if i>1 and j==target:
                cell.value=Decimal(result[i-2])
                cell.number_format=fmt
            else:
                if ILLEGAL_CHARACTERS_RE.search(value):raise ValueError('表格中含有不能导出的控制字符')
                cell.value=value
                cell.data_type='s'
            cell.font=Font(name='MiSans',bold=i==1 or generated,color='FFFFFF' if i==1 else '125FC4' if generated else '183153')
            cell.fill=PatternFill('solid',fgColor='244892' if i==1 else 'DEF4F1' if generated else 'F2F6FB' if i%2==0 else 'FFFFFF')
            cell.alignment=Alignment(vertical='center')
        sheet.row_dimensions[i].height=27 if i>1 else 32
    for j,key in enumerate(task['headers'],1):
        sheet.column_dimensions[get_column_letter(j)].width=max(18,min(42,len(key)*2+6))
    sheet.auto_filter.ref=sheet.dimensions
    out=io.BytesIO()
    doc.save(out);doc.close()
    raw=out.getvalue()
    check=load_workbook(io.BytesIO(raw),read_only=True,data_only=False)
    try:
        saved=list(check.active.values)
        if len(saved)!=len(result)+1 or saved[0]!=tuple(task['headers']):raise ValueError('导出后列或行数不匹配')
        for i,row in enumerate(saved[1:]):
            if Decimal(str(row[target]))!=Decimal(result[i]):raise ValueError('导出后精度不一致，请检查数值范围')
            if any(j!=target and (v or '')!=task['values'][i][j] for j,v in enumerate(row)):raise ValueError('导出后源数据不匹配')
    finally:check.close()
    return raw

def identity(task):
    desc={k:task[k] for k in ('kind','fields','column','places','interface')}
    return f.digest(desc)[:20],desc

def display(code,fields):
    pretty=code.replace('*','×').replace('/','÷')
    return re.sub(r'\b[xyz]\b',lambda m:'「'+fields['xyz'.index(m[0])]+'」',pretty)

def load_task(req,read=False):
    if req['action']=='sensor':return sensor(req['device'],read)
    if req['action']=='table':return table(req['file'],req['column'],req.get('fields'),req.get('places',2))
    raise ValueError('不支持的工具类型')

def validate(req,management=False):
    if not isinstance(req,dict):raise ValueError('格式错误')
    action=req.get('action')
    if action=='list':return dict(action=action)
    if action=='sensor':
        if not re.fullmatch(r'hwmon\d+\.temp\d+',str(req.get('device',''))):raise ValueError('请选择检测到的温度接口')
        return dict(action=action,device=str(req['device']))
    if action=='table':
        if not all(isinstance(req.get(k),str) and req[k].strip() and len(req[k])<=320 for k in ('file','column')):
            raise ValueError('请指定文件和列名')
        data={k:req[k] for k in ('action','file','column','places','fields','expression') if k in req}
        if 'fields' in data and (not isinstance(data['fields'],list) or not all(isinstance(h,str) and len(h)<=48 for h in data['fields'])):
            raise ValueError('无效的输入列')
        if 'expression' in data and (not isinstance(data['expression'],str) or len(data['expression'])>180):raise ValueError('公式最长 180 个字符')
        return data
    if management and action in ('rollback','disable','enable','delete') and re.fullmatch(r'[a-f0-9]{20}',str(req.get('id',''))):
        return dict(action=action,id=str(req['id']))
    raise ValueError('请在工具面板内管理授权与版本')

class Tools:
    def __init__(self,session):
        self.session=session
        self.lock=threading.RLock()
        self.pending={}
        self.base=Path.home()/'.local/share/agentos/tools'

    def state(self,key):
        file=self.base/(key+'.json')
        if not file.exists():return {}
        if file.is_symlink() or not file.is_file() or file.stat().st_size>65536:raise ValueError('工具记录异常')
        try:
            state=json.loads(file.read_text())
            if state['id']!=key or f.digest(state['schema'])[:20]!=key:raise ValueError
            if type(state['active']) is not bool or not 1<=len(state['versions'])<=4:raise ValueError
            for record in state['versions']:
                if not isinstance(record['code'],str) or record['origin'] not in f.ORIGINS:raise ValueError
                if not all(k in record for k in ('abi','version','runtime','check','checks')):raise ValueError
        except (KeyError,ValueError,TypeError):raise ValueError('工具版本校验不一致') from None
        return state

    def save(self,state):
        self.base.mkdir(parents=True,exist_ok=True,mode=0o700)
        if self.base.is_symlink() or self.base.stat().st_mode&0o077:raise ValueError('个人工具目录权限异常')
        temp=tempfile.NamedTemporaryFile(dir=self.base,mode='w',delete=False)
        try:
            with temp:
                temp.write(json.dumps(state,ensure_ascii=False))
                temp.flush();os.fsync(temp.fileno())
            Path(temp.name).replace(self.base/(state['id']+'.json'))
        finally:Path(temp.name).unlink(missing_ok=True)

    def info(self,s):
        v=s['versions'][0]
        return dict(id=s['id'],title=s['title'],schema=s['schema'],active=s['active'],version=v['version'],
                    origin=f.ORIGINS[v['origin']],formula=display(v['code'],s['schema']['fields']),
                    checks=v['checks'],previous=len(s['versions'])>1,validated=v['runtime']==f.runtime())

    def list(self):
        items=[]
        for p in sorted(self.base.glob('*.json')):
            if re.fullmatch('[0-9a-f]{20}',p.stem):items.append(self.info(self.state(p.stem)))
        chat=self.session.chat
        return dict(tools=items,sensors=sensors(),runtime=f.runtime(),
                    model=bool(chat and chat.poll() is None))

    def plan(self,request):
        req=validate(request)
        task=load_task(req)
        key,schema=identity(task)
        with self.lock:state=self.state(key)
        if state and not state['active']:raise ValueError('此工具已停用，请在「我的工具」中启用')
        history=state.get('versions',[])
        if not state and len(list(self.base.glob('*.json')))>=32:raise ValueError('请先移除不再使用的工具')
        if task['kind']=='table' and not task['known'] and not history:raise ValueError('请至少填写三行结果作为样例')
        record,values,mode,rejected=f.solve(task,history,self.session.chat,req.get('expression'))
        old=next((v for v in history if v['code']==record['code'] and v['check']==record['check'] and v['abi']==record['abi']),None)
        version=old['version'] if old else state.get('sequence',0)+1
        if mode=='update' and old is not None:mode='reuse' if history[0]==old else 'fallback'
        record.update(version=version,checks=max(len(task['known']),old['checks'] if old else 0),
                      runtime=f.runtime(),verified=int(time.time()))
        if old:record['origin']=old['origin']
        token=secrets.token_hex(20)
        now=time.monotonic()
        with self.lock:
            stale=[k for k,v in self.pending.items() if v['until']<now]
            for k in stale:self.pending.pop(k,None)
            if len(self.pending)>=8:raise ValueError('请先处理已打开的确认请求')
            self.pending[token]=dict(until=now+300,req=req,key=key,record=record,prior=f.digest(state),
                                     revision=task.get('revision'),mode=mode,rejected=rejected)
        return dict(token=token,title=task['title'],schema=schema,id=key,version=version,mode=mode,
                    rejected=rejected,checks=len(task['known']),fill=len(task['rows'])-len(task['known']),
                    formula=display(record['code'],task['fields']),origin=f.ORIGINS[record['origin']],
                    file=task.get('path'),device=task.get('device'))

    def approve(self,token):
        with self.lock:
            candidate=self.pending.pop(token,None)
            if not candidate or candidate['until']<time.monotonic():raise ValueError('授权请求已过期，请重新生成')
            key=candidate['key']
            state=self.state(key)
            if f.digest(state)!=candidate['prior']:raise ValueError('工具版本或授权已改变，请重新确认')
            task=load_task(candidate['req'],True)
            current,schema=identity(task)
            if key!=current or task.get('revision')!=candidate['revision']:raise ValueError('源数据或设备已改变，请重新确认')
            record=candidate['record']
            if record['runtime']!=f.runtime():raise ValueError('运行环境发生变化，需要重新验证')
            checked=f.solve(task,[record])
            values=checked[1]
            result=dict(id=key,version=record['version'],mode=candidate['mode'],origin=f.ORIGINS[record['origin']],
                        rejected=candidate['rejected'],checks=len(task['known']))
            if task['kind']=='sensor':
                # The real reading is an independent check against the declared unit.
                raw=Decimal(task['rows'][-1][0])
                if Decimal(values[-1])!=(raw/1000).quantize(Decimal('0.01'),rounding='ROUND_HALF_UP'):
                    raise ValueError('设备单位复验失败，未保存此工具')
                result.update(device=task['device'],title=task['title'],temperature=values[-1],unit='℃')
            else:
                content=xlsx(task,values)
                original=Path(task['path'])
                for n in range(1,1001):
                    suffix='' if n==1 else ' ('+str(n)+')'
                    output=original.with_name(original.stem[:50]+' · 补全'+suffix+'.xlsx')
                    if not os.path.lexists(ws.ROOT/output):break
                else:raise ValueError('同名副本过多，请先整理工作文件')
                result.update(path=str(output),target=task['target'],filledRows=[i+1 for i in range(len(values)) if i not in task['known']],filled=len(values)-len(task['known']),rows=len(values),
                              total=format(sum(map(Decimal,values)),'f'))
            versions=[record]+[v for v in state.get('versions',[]) if v['version']!=record['version']]
            updated=dict(id=key,title=task['title'],schema=schema,active=True,versions=versions[:4],
                         sequence=max(state.get('sequence',0),record['version']))
            if not state and len(list(self.base.glob('*.json')))>=32:raise ValueError('请先移除不再使用的工具')
            if task['kind']=='table':
                target=ws.inside(output)
                if target!=ws.ROOT/output:raise ValueError('输出路径已改变')
                checksum=ws.atomic(target,content,None)
                try:self.save(updated)
                except Exception:
                    if target.is_file() and not target.is_symlink() and target.stat().st_size==len(content) and ws.revision(target.read_bytes())==checksum:
                        target.unlink()
                    raise
            else:self.save(updated)
            return result

    def manage(self,req):
        req=validate(req,True)
        action,key=req['action'],req['id']
        state=self.state(key)
        if not state:raise ValueError('找不到该工具')
        if action=='delete':
            (self.base/(key+'.json')).unlink()
            return True
        if action=='rollback':
            if len(state['versions'])<2:raise ValueError('没有可恢复版本')
            v=state['versions'][1]
            fields=state['schema']['fields']
            probe=f.evaluate([v['code']],f.checks(len(fields)),state['schema']['places'])[0]
            if not probe or f.digest(probe)!=v['check'] or v['abi']!=f.ABI:raise ValueError('旧版本未通过复验')
            state['versions'][0],state['versions'][1]=v,state['versions'][0]
        elif action in ('enable','disable'):state['active']=action=='enable'
        else:raise ValueError('请重新选择操作')
        self.save(state)
        return self.info(state)

    def handle(self,op,d):
        if op=='adaptPlan':return self.plan(d)
        with self.lock:
            if op=='adaptList':return self.list()
            if op=='adaptApply':return self.approve(d['token'])
            if op=='adaptCancel':
                self.pending.pop(d['token'],None)
                return True
            if op=='adaptManage':
                data=self.manage(d)
                self.pending.clear()
                return data
        raise ValueError('未知的适配操作')
