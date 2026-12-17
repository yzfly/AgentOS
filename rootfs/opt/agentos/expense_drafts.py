"""Explicit personal checkpoints. Never save the OCR cache, permissions or an export request."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import stat
import time

import reimburse
import workspace as ws

DIR=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
LIMIT=4*1024**2
CHANGED='其他窗口已更新这份草稿，请重新打开，或另存一份'
MISSING='找不到这份核对草稿，请返回列表刷新'
INVALID='核对草稿已损坏或权限异常，未载入'

@contextmanager
def directory(write=False):
    """Use pinned directories for lookup, locking and publication, including during a rename."""
    fd=None
    try:
        fd=os.open(Path.home(),DIR)
        for name in ('.local','share','agentos','expense-drafts'):
            try:child=os.open(name,DIR,dir_fd=fd)
            except FileNotFoundError:
                if not write:
                    yield None
                    return
                try:
                    os.mkdir(name,0o700,dir_fd=fd)
                    os.fsync(fd)
                except FileExistsError:pass
                child=os.open(name,DIR,dir_fd=fd)
            os.close(fd)
            fd=child
            info=os.fstat(fd)
            if info.st_uid!=os.getuid() or info.st_mode & (0o077 if name=='expense-drafts' else 0o022):
                raise ValueError('请检查个人草稿目录的权限')
        fcntl.flock(fd,fcntl.LOCK_EX if write else fcntl.LOCK_SH)
        yield fd
    except OSError:
        raise ValueError('无法访问个人核对草稿，请检查可用空间和目录权限') from None
    finally:
        if fd is not None:os.close(fd)

def encode(value):
    try:body=json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
    except (UnicodeError,ValueError,TypeError):raise ValueError(INVALID) from None
    if len(body)>LIMIT:raise ValueError('核对草稿过大，请分批处理')
    return body

def key(value):
    if not isinstance(value,str) or not re.fullmatch('[0-9a-f]{32}',value):
        raise ValueError('请使用完整的草稿编号')
    return value

def load(fd,ident,version=None):
    name=key(ident)+'.json'
    if fd is None:raise ValueError(MISSING)
    try:
        with os.fdopen(os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd),'rb') as f:
            info=os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077 or info.st_nlink!=1:
                raise ValueError(INVALID)
            raw=f.read(LIMIT+1)
        if len(raw)>LIMIT:raise ValueError(INVALID)
        item=json.loads(raw)
        revision=item.pop('version')
        if item['id']!=ident or item['schema'] not in (1,2) or ws.revision(encode(item))!=revision:raise ValueError(INVALID)
    except FileNotFoundError:raise ValueError(MISSING) from None
    except (OSError,ValueError,TypeError,AttributeError,KeyError,RecursionError):raise ValueError(INVALID) from None
    if version is not None and version!=revision:raise ValueError(CHANGED)
    return dict(item,version=revision)

def ref(item):
    return dict(id=item['id'],version=item['version'])

def listing():
    rows=[]
    with directory() as fd:
        if fd is None:return rows
        for name in os.listdir(fd):
            if not re.fullmatch('[0-9a-f]{32}\\.json',name):continue
            try:item=load(fd,name[:-5])
            except ValueError:continue
            params=item['input']
            paths=params.get('paths') or [params['path']]
            rows.append(dict(**ref(item),when=item['when'],file=paths[0],files=len(paths),
                             period=params['period'],editing=item['edit']['line'] if item['edit'] else None,
                             count=item['count'],pending=item['pending']))
    return sorted(rows,key=lambda item:-item['when'])

def checkpoint(d):
    source=d.get('input')
    if type(source)!=dict or not source.get('revision'):raise ValueError('请先读取原件')
    params={k:source[k] for k in ('path','paths','period','template','revision','changes') if k in source}
    params.setdefault('changes',{})
    params.setdefault('template','')
    # Reconstruct all decisions and reject a changed original or template before writing.
    review=reimburse.review(params)
    params['period']=review['period']
    edit=d.get('edit')
    if edit is not None:
        if type(edit)!=dict or type(edit.get('line'))!=int or type(edit.get('fields'))!=dict:
            raise ValueError('请检查正在修改的行')
        row=next((r for r in review['rows'] if r['line']==edit['line']),None)
        if not row or set(edit['fields'])-set(reimburse.FIELDS):raise ValueError('请检查正在修改的字段')
        # Keep uncommitted edits separate from decisions. A partially typed amount is not a confirmation.
        fields={}
        for k,v in edit['fields'].items():
            reimburse.clean(v)
            if v!=row['value'][k]:fields[k]=v
        edit=dict(line=row['line'],fields=fields)
    old=d.get('ref')
    if old is not None and (type(old)!=dict or not old.get('version')):raise ValueError(CHANGED)
    ident=key(old.get('id')) if old is not None else secrets.token_hex(16)
    item=dict(schema=2,basis=basis(review),id=ident,when=time.time(),input=params,edit=edit,
              count=review['count'],pending=review['pending'])
    item['version']=ws.revision(encode(item))
    body=encode(item)
    with directory(True) as fd:
        if old is not None:load(fd,ident,old['version'])
        temp='.'+secrets.token_hex(16)
        file=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
        try:
            with os.fdopen(file,'wb') as f:
                f.write(body)
                f.flush()
                os.fsync(f.fileno())
            name=ident+'.json'
            if old is not None:os.replace(temp,name,src_dir_fd=fd,dst_dir_fd=fd)
            else:
                # A new randomly named draft must not overwrite any existing file.
                os.link(temp,name,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
                os.unlink(temp,dir_fd=fd)
            os.fsync(fd)
        finally:
            try:os.unlink(temp,dir_fd=fd)
            except FileNotFoundError:pass
    return ref(item)

def read(ident,version=None):
    with directory() as fd:return load(fd,ident,version)

def remove(ident,version):
    if not version:raise ValueError(CHANGED)
    with directory(True) as fd:
        load(fd,ident,version)
        os.unlink(ident+'.json',dir_fd=fd)
        os.fsync(fd)
    return True

def identity(report):
    # Bind every page to the same original bytes, position, and path, independently
    # of OCR or template selection. Only the digest leaves this function.
    if 'receipt' in report['rows'][0]:
        units=[[r['line'],r['receipt']['path'],r['receipt']['sha'],r['receipt']['page']] for r in report['rows']]
    else:
        units=[report['path'],report['sourceHash'],[r['line'] for r in report['rows']]]
    return ws.revision(encode(units))

def basis(report):
    return dict(original=identity(report),extraction=report['sourceHash'],template=report['templateHash'],
                program=(report.get('program') or {}).get('proof',''))

def reopen(d):
    """Compute fresh values before exposing any old edits or decisions."""
    if not d.get('version'):raise ValueError(CHANGED)
    item=read(d.get('id'),d['version'])
    params=item['input']
    clean={k:params[k] for k in ('paths','path','template','period') if k in params}
    run={k:d[k] for k in ('job','powerKey','low') if k in d}
    current=reimburse.review(dict(clean,**run))
    read(item['id'],item['version'])
    if current['revision']==params['revision']:
        return dict(input=params,review=reimburse.review(params),edit=item['edit'])
    old=item.get('basis')
    if item['schema']==1 or not old:
        raise ValueError('旧版草稿的原件或模板已变化，无法独立验证原件。请恢复原版本或重新导入')
    now=basis(current)
    if old['original']!=now['original']:
        raise ValueError('原件内容或页码已变化，未带入旧修改。请恢复原件或重新导入')
    reasons=[]
    if old['extraction']!=now['extraction']:reasons.append('识别结果')
    if old['template']!=now['template'] or old['program']!=now['program']:reasons.append('报销模板')
    if not reasons:raise ValueError('无法确认变化范围，请重新导入')
    groups=[]
    index=0
    for row in current['rows']:
        line=row['line']
        patch=params['changes'].get(str(line),{})
        pending=item['edit'] if item['edit'] and item['edit']['line']==line else None
        if not patch and not pending:continue
        fields=[]
        for field,descriptions in reimburse.FIELDS.items():
            choices=[]
            for origin,values in [('上次填写',patch),('尚未确认',pending['fields'] if pending else {})]:
                if field not in values:continue
                index+=1
                choices.append(dict(n=index,origin=origin,value=values[field]))
            if choices:
                fields.append(dict(key=field,label=descriptions[0],current=row['value'][field],choices=choices))
        evidence=row.get('receipt')
        label=(evidence['path']+' · 第 '+str(evidence['page'])+' 页') if evidence else '第 '+str(line)+' 行'
        prior={'omit':'上次排除','keep':'上次计入'}.get(patch.get('choice'),'')
        groups.append(dict(line=line,label=label,prior=prior,fields=fields))
    return dict(compare=dict(revision=current['revision'],reasons=reasons,groups=groups,
                             columns=current['columns'],period=current['period']))

def transfer(d):
    """No writes. Rebuild the candidate set from the same immutable sources."""
    result=reopen(dict(id=d.get('id'),version=d.get('version')))
    diff=result.get('compare')
    if not diff or diff['revision']!=d.get('revision'):
        raise ValueError('对照期间内容已变化，请重新打开草稿')
    wanted=d.get('selected')
    if type(wanted)!=list or not all(type(n)==int for n in wanted) or len(wanted)!=len(set(wanted)):
        raise ValueError('请核对所选修改')
    remaining=set(wanted)
    changes={}
    for group in diff['groups']:
        patch={'choice':'check'}
        for field in group['fields']:
            for choice in field['choices']:
                if choice['n'] in remaining:
                    if field['key'] in patch:raise ValueError('每个字段只能选择一个版本')
                    patch[field['key']]=choice['value']
                    remaining.remove(choice['n'])
        changes[str(group['line'])]=patch
    if remaining:raise ValueError('所选修改已失效')
    item=read(d.get('id'),d['version'])
    params=dict(item['input'],revision=diff['revision'],changes=changes)
    checked=reimburse.review(params)
    read(item['id'],item['version'])
    return dict(input=params,review=checked,edit=None)

def terminal_compare(diff,plain,prompt):
    print('原件一致，'+'、'.join(diff['reasons'])+'已变化。本次核对不覆盖旧草稿。')
    print('当前表头  '+plain(' / '.join(diff['columns'])))
    for group in diff['groups']:
        print(plain(group['label']),group['prior'] or '请重新核对')
        for field in group['fields']:
            print(field['label'],'当前',plain(field['current']) or '空')
            for option in field['choices']:
                print(' ',option['n'],option['origin'],plain(option['value']) or '清空')
    text=prompt('输入要带入的编号，用空格分隔。输入 NEW 仅用当前值，回车取消 > ')
    if not text:return None
    if text=='NEW':return []
    try:return [int(n) for n in text.split()]
    except ValueError:raise ValueError('请输入候选编号') from None

def dispatch(op,d):
    if op=='expenseDraftOpen':return reopen(d)
    if op=='expenseDraftTransfer':return transfer(d)
    if op=='expenseDraftList':return listing()
    if op=='expenseDraftSave':return checkpoint(d)
    if op=='expenseDraftRead':
        if not d.get('version'):raise ValueError(CHANGED)
        return read(d.get('id'),d['version'])
    if op=='expenseDraftDelete':return remove(d.get('id'),d.get('version'))
    raise ValueError('未知的草稿操作')
