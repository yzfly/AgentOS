"""Local AgentOS document and device operations, run as the desktop user."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path.cwd().resolve()
LOCK = threading.Lock()
MAX_TEXT = 4 * 1024 ** 2
MEDIA = {'.webm','.mp4','.ogv','.m4v','.ogg','.mp3','.wav','.m4a','.flac','.opus'}
def inside(name):
    p = (ROOT / name).resolve()
    if not p.is_relative_to(ROOT):
        raise ValueError('只能在当前工作空间内操作')
    return p

def revision(data):
    return hashlib.sha256(data).hexdigest()

def atomic(path, body, old):
    if not path.parent.is_dir() or len(body) > MAX_TEXT:
        raise ValueError('请检查目录与文件大小，编辑上限 4 MiB')
    with LOCK:
        tmp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
        try:
            with tmp:
                tmp.write(body)
                tmp.flush()
                os.fsync(tmp.fileno())
            if not old:
                os.link(tmp.name, path)
            else:
                if path.stat().st_size > MAX_TEXT or revision(path.read_bytes()) != old:
                    raise ValueError('文件已被其他任务修改，请另存或重新打开')
                os.chmod(tmp.name, path.stat().st_mode & 0o777)
                os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    return revision(body)

def command(args, timeout=12):
    result = subprocess.run(args, capture_output=True, timeout=timeout, check=True)
    return result.stdout

def office(path):
    with zipfile.ZipFile(path) as z:
        if len(z.filelist) > 2048 or sum(x.file_size for x in z.filelist) > 48*1024**2:
            raise ValueError('文档过大')
        if path.suffix.lower() == '.xlsx':
            import openpyxl
            book = openpyxl.load_workbook(path, read_only=True, data_only=True)
            try:
                sheets={}
                money={}
                report={'报销明细','分类合计','核对记录'}<=set(book.sheetnames)
                for sheet in book.worksheets[:8]:
                    rows=[]
                    sheets[sheet.title]=rows
                    for row in sheet.iter_rows(max_row=min(sheet.max_row or 100,500),max_col=min(sheet.max_column or 20,50)):
                        if report and len(rows)==1 and sheet.title in ('报销明细','分类合计'):
                            # Company-defined labels may be unrelated to the type of the column.
                            columns=[i for i,c in enumerate(row) if c.data_type=='n' and c.value is not None and c.number_format=='#,##0.00']
                            if len(columns)==1:money[sheet.title]=columns[0]
                        rows.append([str(c.value) if c.value is not None else '' for c in row])
                return dict(sheets=sheets,moneyColumns=money) if money else dict(sheets=sheets)
            finally:
                book.close()
        parts = ['word/document.xml'] if path.suffix.lower() == '.docx' else sorted(
            [x for x in z.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml',x)],
            key=lambda x: int(re.search(r'\d+',x)[0]))
        pages = []
        for name in parts:
            doc = ET.fromstring(z.read(name))
            pages.append('\n'.join(''.join(t.text or '' for t in node.iter() if t.tag.endswith('}t'))
                                   for node in doc.iter() if node.tag.endswith('}p')))
        return {'document':'\n\n──────\n\n'.join(pages)}

def data_url(mime, data):
    return 'data:' + mime + ';base64,' + base64.b64encode(data).decode()

def read_file(p, page):
    ext = p.suffix.lower()
    if not p.is_file() or p.stat().st_size > 64*1024**2:
        raise ValueError('文件不存在或超过 64 MiB')
    if ext == '.pdf':
        meta = command(['pdfinfo', str(p)]).decode(errors='replace')
        pages = int(re.search(r'Pages:\s+(\d+)',meta)[1])
        page = str(max(1,min(pages,int(page))))
        data = command(['pdftoppm','-singlefile','-scale-to','1350','-f',page,'-l',page,'-png',str(p)],30)
        return {'pages':pages,'image':data_url('image/png',data)}
    if ext in ('.docx','.xlsx','.pptx'):
        return office(p)
    if ext in ('.png','.jpg','.jpeg','.gif','.webp','.bmp'):
        from PIL import Image
        with Image.open(p) as im:
            im.thumbnail((2200,2200))
            data = io.BytesIO()
            im.convert('RGBA').save(data,'PNG')
            return {'image':data_url('image/png',data.getvalue())}
    if p.stat().st_size > MAX_TEXT:
        raise ValueError('文本编辑限 4 MiB')
    data = p.read_bytes()
    if b'\0' in data:
        raise ValueError('不支持的二进制文件')
    return {'text':data.decode(), 'revision':revision(data)}

def status():
    disk = shutil.disk_usage(ROOT)
    info = {k:int(v.split()[0]) for k,v in (s.split(':') for s in Path('/proc/meminfo').read_text().splitlines())}
    return dict(kernel=platform.release(), machine=platform.machine(), python=platform.python_version(),
                free=round(disk.free/2**30,2), total=round(disk.total/2**30,2),
                memory=round(info['MemAvailable']/1024), ram=round(info['MemTotal']/1024),
                uid=os.getuid(), tasks=len(list(Path('/proc').glob('[0-9]*'))),
                net=[x.name for x in Path('/sys/class/net').glob('*') if x.name!='lo' and (x/'operstate').read_text().strip()=='up'],
                rust=command(['rustc','-V'],30).decode().split()[1])

def dispatch(op,d):
    if op in ('expenseDraftList','expenseDraftSave','expenseDraftRead','expenseDraftDelete','expenseDraftOpen','expenseDraftTransfer'):
        import expense_drafts,power_tasks
        try:return expense_drafts.dispatch(op,d)
        except power_tasks.Paused as paused:
            if op!='expenseDraftOpen' or not d.get('job'):raise
            return dict(powerPause=str(paused),key=paused.key)
    if op in ('powerPaused','powerForget'):
        import power_tasks
        if d.get('kind') not in ('receipts','photos'):raise ValueError('暂存类型无效')
        if op=='powerPaused':return power_tasks.listing(d['kind'])
        return power_tasks.forget(d['kind'],d['key'])
    if op=='receiptInbox':
        import receipt_pack
        return dict(ready=receipt_pack.available())
    if op in ('receiptPack','receiptImport'):
        import receipt_pack
        return receipt_pack.inspect(d,op=='receiptImport')
    if op in ('receiptTools','receiptInstall','receiptProgress'):
        import receipt_scan
        return receipt_scan.tools(op)
    if op in ('receiptPreview','receiptState','receiptStop'):
        import receipt_scan
        if op=='receiptPreview':return receipt_scan.preview(d)
        return receipt_scan.state(op,d)
    if op in ('expenseFormat','expenseFormatStatus','expenseFormatManage'):
        import expense_format
        if op=='expenseFormatManage':return expense_format.manage(d)
        if op=='expenseFormatStatus':return expense_format.status(d.get('template'))
        return expense_format.plan(d.get('template'))
    if op in ('expenseRecall','expenseRemember','expenseForget'):
        import reimburse
        return reimburse.template_setting(op,d)
    if op in ('expenseReview','expenseExport'):
        import reimburse,power_tasks
        try:return reimburse.review(d) if op=='expenseReview' else reimburse.export(d)
        except power_tasks.Paused as paused:
            if op!='expenseReview' or not d.get('job'):raise
            return dict(powerPause=str(paused),key=paused.key)
    if op.startswith("photos"):
        import photo_sort
        return photo_sort.dispatch(op,d)
    if op in ('findLocal','mediaProgress','saveMediaProgress'):
        import media_library
        if op=='findLocal':return media_library.search(d)
        return media_library.progress(d,op=='saveMediaProgress')
    if op=="template":return template(d["name"])
    if op == 'status':
        return status()
    p = inside(d.get('path','.'))
    if op == 'ls':
        items = []
        for x in p.iterdir():
            if x.name.startswith('.') or x.is_symlink() or not (x.is_dir() or x.is_file()):
                continue
            items.append(dict(name=x.name,path=str(x.relative_to(ROOT)),dir=x.is_dir(),
                              size=x.stat().st_size,mtime=int(x.stat().st_mtime)))
        return sorted(items,key=lambda x:(not x['dir'],x['name'].lower()))
    if op == 'read':
        return read_file(p,d.get('page',1))
    if op == "install":
        data = p.read_bytes()
        if len(data) > 65536 or revision(data) != d["revision"]:
            raise ValueError("技能已改变或超过 64 KiB")
        match = re.match(r"---\nname: ([a-z][a-z0-9-]{0,62})\ndescription: .+?\n---\n",data.decode())
        if not match:
            raise ValueError("缺少 name 与 description 元数据")
        target=Path.home()/".freehand"/"skills"/match[1]
        target.mkdir(parents=True,exist_ok=False)
        atomic(target/"SKILL.md",data,None)
        return match[1]
    if op == 'save':
        return atomic(p,d['text'].encode(),d.get('revision'))
    if op == 'mkdir':
        p.mkdir()
        return True
    if op == 'rename':
        other=inside(d['to'])
        if other.exists() or p == ROOT:
            raise ValueError('目标已存在')
        p.rename(other)
        return True
    if op == 'trash':
        if p == ROOT:
            raise ValueError('不能移动工作区')
        folder = ROOT/'.Trash'
        folder.mkdir(exist_ok=True)
        dest=inside(folder/(str(time.time_ns())+'-'+p.name))
        p.rename(dest)
        return str(dest.relative_to(ROOT))
    raise ValueError('未知操作')

def template(name):
    today=time.strftime('%Y-%m-%d')
    if name=='budget':
        from openpyxl import Workbook
        from openpyxl.styles import Alignment,Font,PatternFill
        book=Workbook()
        sheet=book.active
        sheet.title='家庭预算'
        sheet.append(['项目','预算（元）','实际（元）','结余（元）','说明'])
        for n,category in enumerate(['住房','餐饮','交通','日用','教育','健康','娱乐','其他'],2):
            sheet.append([category,None,None,'=B%d-C%d'%(n,n),''])
        sheet.append(['合计','=SUM(B2:B9)','=SUM(C2:C9)','=SUM(D2:D9)',''])
        for row in sheet.rows:
            for c in row:
                head=c.row==1
                c.font=Font(name='Noto Sans CJK SC',bold=head or c.row==10,color='FFFFFF' if head else '203855')
                c.fill=PatternFill('solid',fgColor='2F58AC' if head else 'D7EBFD' if c.row==10 else 'F0F5FB' if c.row%2==0 else 'FFFFFF')
                if not head and c.column in (2,3,4):c.number_format='#,##0.00;[Red]-#,##0.00;–'
                c.alignment=Alignment(vertical='center')
            sheet.row_dimensions[row[0].row].height=27
        sheet.freeze_panes='B2'
        for c in 'ABCDE':sheet.column_dimensions[c].width=28 if c=='E' else 18
        data=io.BytesIO();book.save(data);book.close()
        body,title,ext=data.getvalue(),'家庭预算','xlsx'
    else:
        title,parts={'minutes':('会议纪要',['参会人','议题','决定','待办事项','负责人和截止日期']),
                     'weekly':('项目周报',['本周进展','关键指标','风险与支持','下周计划'])}[name]
        body=('# '+title+' · '+today+'\n\n'+'\n\n'.join('## '+p+'\n\n- ' for p in parts)+'\n').encode()
        ext='md'
    path=title+' '+today+'-'+str(time.time_ns())[-8:]+'.'+ext
    atomic(inside(path),body,None)
    return path
