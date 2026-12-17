"""Local, opt-in receipt extraction. All recognized amounts need human review."""
from collections import OrderedDict
from contextlib import contextmanager
from pathlib import Path
import io,json,os,re,shutil,subprocess,tempfile,threading,time,unicodedata

import workspace as ws
import power_tasks

EXTENSIONS=('.jpg','.jpeg','.png','.webp','.pdf')
FILES=12
PAGES=16
MAX_FILE=8*1024*1024
LANG='chi_sim+eng'
LOCK=threading.Lock()
QUEUE=threading.BoundedSemaphore(1)
JOBS={}
# Only the current process can reuse the last batch of text. No pixel data on disk.
CACHE=OrderedDict()

def available():
    if not shutil.which('tesseract'):return False
    try:
        langs=subprocess.check_output(['tesseract','--list-langs'],timeout=4,stderr=subprocess.DEVNULL).decode().splitlines()
        return all(k in langs for k in LANG.split('+'))
    except (subprocess.SubprocessError,OSError,UnicodeError):return False

def tools(op):
    import apps
    if op=='receiptTools':return dict(ready=available(),owner=os.getuid()==1000)
    if op=='receiptInstall' and os.getuid()!=1000:raise ValueError('请由首位用户安装识别组件')
    return apps.rpc('install' if op=='receiptInstall' else 'status',apps.OCR_KEY)

def supported(name):
    return isinstance(name,str) and name.lower().endswith(EXTENSIONS)

def source_names(d):
    if 'paths' in d:
        names=d['paths']
        if 'path' in d or type(names)!=list or not 1<=len(names)<=FILES:
            raise ValueError('一次请选择 1 到 12 个票据文件')
    elif supported(d.get('path')):
        names=[d['path']]
    else:return None
    if not all(map(supported,names)):raise ValueError('票据格式限 PNG、JPEG、WebP 和 PDF')
    if len(set(names))!=len(names):raise ValueError('选择了重复路径，请每份文件只选一次')
    return names

def load(name):
    import reimburse
    return reimburse.read(name,extensions=EXTENSIONS,limit=MAX_FILE)

def check(job):
    if job.get('cancel'):raise ValueError('已停止识别，未生成表格')

def state(op,d):
    with LOCK:
        job=JOBS.get(d.get('job'))
        if job is None:return {'active':False}
        if op=='receiptStop':job['cancel']=True
        return dict(job,active=True)

@contextmanager
def work(key):
    if not isinstance(key,str) or len(key)>80:raise ValueError('无效的任务编号')
    if not QUEUE.acquire(blocking=False):raise ValueError('已有一批票据正在识别，请稍后再试')
    job={'file':0,'page':0}
    try:
        if key:
            with LOCK:JOBS[key]=job
        yield job
    finally:
        with LOCK:JOBS.pop(key,None)
        QUEUE.release()

def run(cmd,data,job,limit=1024*1024):
    check(job)
    env={**os.environ,'OMP_THREAD_LIMIT':'2','LC_ALL':'C'}
    with tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as source:
        source.write(data)
        source.seek(0)
        try:
            child=subprocess.Popen(cmd,stdin=source,stdout=out,stderr=subprocess.DEVNULL,env=env)
        except OSError as e:raise ValueError('识别组件不可用，请检查安装') from e
        try:
            deadline=time.monotonic()+24
            while True:
                check(job)
                if time.monotonic()>deadline:raise ValueError('单页识别超时，请缩小或拆分文件')
                if os.fstat(out.fileno()).st_size>limit:raise ValueError('页面内容过多，请拆分文件')
                try:
                    child.wait(timeout=.15)
                    break
                except subprocess.TimeoutExpired:continue
            if child.returncode:raise ValueError('无法解析文件，请检查是否损坏或加密')
            if out.tell()>limit:raise ValueError('页面内容过多，请拆分文件')
            out.seek(0)
            return out.read(limit+1)
        finally:
            if child.poll() is None:child.kill()
            child.wait()

def raster(data,pdf,page,job):
    from PIL import Image,ImageOps
    if pdf:
        data=run(['pdftoppm','-f',str(page),'-l',str(page),'-scale-to','1800','-singlefile','-png','-'],data,job,14*1024*1024)
    try:
        with Image.open(io.BytesIO(data),formats=['PNG','JPEG','WEBP']) as source:
            if source.width*source.height>24000000 or getattr(source,'n_frames',1)!=1:
                raise ValueError('请使用 2400 万像素以内的单张图片')
            source.thumbnail((2100,2100))
            image=ImageOps.exif_transpose(source)
            if image.mode in ('RGBA','LA','P'):
                alpha=image.convert('RGBA')
                image=Image.new('RGB',alpha.size,'white')
                image.paste(alpha,mask=alpha.getchannel('A'))
            return image.convert('RGB')
    except (OSError,Image.DecompressionBombError) as exc:
        raise ValueError('图片损坏或尺寸过大，请重新选择') from exc

def page_count(data,job):
    info=run(['pdfinfo','-'],data,job,65536)
    pages=re.search(rb'^Pages:\s*([0-9]+)',info,re.M)
    if not pages or int(pages[1])<1:raise ValueError('无法读取 PDF 页数')
    return int(pages[1])

def preview(d):
    name=d.get('path')
    if not supported(name):raise ValueError('文件格式无效')
    data=load(name)
    if ws.revision(data)!=d.get('sha'):raise ValueError('原件发生变化，请重新选择')
    page=d.get('page')
    pdf=name.lower().endswith('.pdf')
    if type(page)!=int or not 1<=page<=PAGES or (not pdf and page!=1):raise ValueError('页码无效')
    img=raster(data,pdf,page,{})
    img.thumbnail((1400,1500))
    out=io.BytesIO()
    img.save(out,format='JPEG',quality=87)
    return {'image':ws.data_url('image/jpeg',out.getvalue())}

def text_ocr(image,job):
    out=io.BytesIO()
    image.save(out,format='PNG')
    text=run(['tesseract','stdin','stdout','-l',LANG,'--psm','6','tsv'],out.getvalue(),job)
    lines={}
    for raw in text.decode(errors='replace').splitlines()[1:]:
        cells=raw.split('\t',11)
        if len(cells)!=12 or cells[0]!='5' or not cells[11].strip():continue
        try:score=float(cells[10])
        except ValueError:continue
        lines.setdefault(tuple(cells[1:5]),[]).append((cells[11],score))
    return [(' '.join(w for w,_ in group), min((s for w,s in group if any(c.isdigit() for c in w)),default=100))
            for group in lines.values()]

def fields(lines,ocr):
    from reimburse import SUPPORTED
    values={}
    totals=[]
    currencies=set()
    evidence=[]
    for raw,confidence in lines:
        s=unicodedata.normalize('NFKC',raw).strip()
        if not s:continue
        line=re.sub(r'(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])','',s)
        evidence.append(line)
        if len(line)>300:continue
        match=re.match(r'^(?:开票日期|消费日期|日期|交易日期|(?:invoice )?date)\s*[:：]?\s*([0-9]{4}[-/.年][0-9]{1,2}[-/.月][0-9]{1,2}日?)\s*$',line,re.I)
        if match and confidence>=65:values.setdefault('date',set()).add(match[1])
        for key,pattern in [('item','类别|项目|费用类别|category|item'),('vendor','商户|商家|销售方|merchant|vendor'),
                            ('number',r'发票号码|发票号|票号|(?:invoice|receipt)(?:\s*(?:number|no\.?|#))?')]:
            m=re.fullmatch('(?:'+pattern+r')\s*[:：]\s*(.{1,80})',line,re.I)
            if not m:continue
            value=m[1].strip()
            if key=='number' and (confidence<65 or not re.fullmatch(r'[a-zA-Z0-9-]{4,40}',value)):continue
            values.setdefault(key,set()).add(value)
        currency=re.fullmatch(r'(?:币种|货币|currency)\s*:\s*(人民币|美元|欧元|[A-Z]{3})',line,re.I)
        codes={'人民币':'CNY','美元':'USD','欧元':'EUR'}
        if currency:currencies.add(codes.get(currency[1],currency[1].upper()))
        # Never use subtotals, tax, invoice numbers or unlabelled numbers as the total.
        line=re.sub(r'^价税合计\s*\(大写\).{1,100}?\(小写\)', '价税合计: ', line)
        label=re.match(r'^(?:价税合计(?:\s*\(小写\))?|应付金额|实付金额|实付|总金额|合计金额|合计|grand\s+total|total\s+due|amount\s+paid|total)(?=\s|:|[¥$€]|$)\s*:?\s*',line,re.I)
        if not label:continue
        total=line[label.end():].strip().upper()
        total=total.replace('人民币','CNY').replace('美元','USD').replace('欧元','EUR').replace('€','EUR')
        m=re.fullmatch(r'([A-Z]{3})?\s*[¥$]?\s*([0-9]{1,9}(?:\.[0-9]{2})?)\s*([A-Z]{3})?',total)
        if not m or (m[1] and m[3] and m[1]!=m[3]):
            totals.append(('',''))
            continue
        code=m[1] or m[3] or ''
        if code:currencies.add(code)
        amount=m[2]
        if confidence<75 or (ocr and '.' not in amount and code not in ('KRW','JPY')):amount=''
        totals.append((code if code in SUPPORTED else '',amount))
    result={k:next(iter(v)) for k,v in values.items() if len(v)==1}
    if len(set(totals))==1:result['currency'],result['amount']=totals[0]
    if len(currencies)==1 and next(iter(currencies)) in SUPPORTED:
        result['currency']=next(iter(currencies))
    if len(currencies)>1:
        result['currency']=''
        result['amount']=''
    return result,'\n'.join(evidence)[:1400]

def extract(data,pdf,page,engine,job):
    lines=[]
    if pdf:
        text=run(['pdftotext','-layout','-f',str(page),'-l',str(page),'-','-'],data,job)
        lines=[(s,100) for s in text.decode(errors='replace').splitlines()]
    values,text=fields(lines,False)
    if text and (values.get('amount') or not engine):return values,text,'pdf'
    img=raster(data,pdf,page,job)
    if not engine:return {},'','manual'
    ocr,raw=fields(text_ocr(img,job),True)
    if text and not ocr:return values,text,'pdf'
    return ocr,raw,'ocr'

def scan(names,job_id='',*,options=None,template_hash=''):
    options=options or {}
    results=[]
    with work(job_id) as job:
        total=0
        files=[]
        for i,name in enumerate(names,1):
            check(job)
            job.update(file=i,page=1)
            data=load(name)
            total+=len(data)
            if total>32*1024**2:raise ValueError('一批票据上限 32 MiB，请分批选择')
            files.append((data,ws.revision(data),name.lower().endswith('.pdf')))
        selection=dict(paths=names,template=options.get('template',''),period=options.get('period',''))
        draft=dict(selection=selection,hashes=[sha for _,sha,_ in files],templateHash=template_hash)
        saved=options.get('powerKey')
        if saved and power_tasks.load('receipts',saved)!=draft:
            raise ValueError('票据、表头或范围已变化，请重新选择。未继续识别')
        engine=available()
        counts=[]
        for data,sha,pdf in files:
            key=(sha,pdf,engine)
            pages=len(CACHE[key]) if key in CACHE else page_count(data,job) if pdf else 1
            counts.append(pages)
            if sum(counts)>PAGES:raise ValueError('一批票据最多 16 页，请分批选择')
        remaining=sum(pages for (_,sha,pdf),pages in zip(files,counts) if (sha,pdf,engine) not in CACHE)
        start=time.monotonic()
        completed=0
        for i,(name,(data,sha,pdf),pages) in enumerate(zip(names,files,counts),1):
            check(job)
            job.update(file=i,page=1)
            key=(sha,pdf,engine)
            if key not in CACHE:
                parsed=[]
                for n in range(1,pages+1):
                    check(job)
                    job.update(page=n)
                    if options.get('low') is not True:
                        elapsed=(time.monotonic()-start)/completed if completed else None
                        note=power_tasks.advice('receipts',remaining,seconds=elapsed)
                        if note:
                            if not job_id:raise ValueError(note+' 未生成表格。')
                            saved=power_tasks.save('receipts',draft)
                            raise power_tasks.Paused(note+' 已暂存文件清单。重启后需重新识别。',saved)
                    parsed.append(extract(data,pdf,n,engine,job))
                    remaining-=1
                    completed+=1
                CACHE[key]=parsed
                while len(CACHE)>24:CACHE.popitem(last=False)
            for n,(values,text,method) in enumerate(CACHE[key],1):
                results.append(dict(path=name,page=n,sha=sha,method=method,text=text,values=values))
            check(job)
    return json.dumps(results,ensure_ascii=False,sort_keys=True).encode()
