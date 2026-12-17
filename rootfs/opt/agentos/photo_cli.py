"""Photo plans and supervised changes in the account's real workspace."""
import os
import sys
import handoff as h
import photo_sort as photos
import workspace

def undo_flags(parser):
    flags=parser.add_mutually_exclusive_group()
    flags.add_argument('--keep-both',action='store_true',help='核对并用新名字移回重名照片')
    flags.add_argument('--defer',action='store_true',help='保留待恢复的记录，稍后再试')

def configure(parser):
    actions=parser.add_subparsers(dest='kind',required=True)
    for cmd,label in [('preview','预览按月整理清单'),('organize','核对清单并移动照片')]:
        op=actions.add_parser(cmd,help=label)
        op.add_argument('path',help='~/agent 下的文件夹')
        op.add_argument('--query',default='',help='只选文件名包含此词的照片')
        edits=op.add_argument_group('使用预览中的完整相对路径，可多次指定')
        edits.add_argument('--month',nargs=2,action='append',default=[],metavar=('PATH','YYYY-MM'))
        edits.add_argument('--skip',action='append',default=[],metavar='PATH')
    history=actions.add_parser('history',help='查看最近可撤销的批次、稍后处理的记录，或按编号查看详情')
    history.add_argument('id',nargs='?')
    undo=actions.add_parser('undo',help='按整理编号核对并撤销')
    undo.add_argument('id')
    undo_flags(undo)

def require_terminal():
    if not all(f.isatty() for f in (sys.stdin,sys.stdout,sys.stderr)):
        raise ValueError('请在交互终端亲自确认，管道不能批准操作')
    if os.environ.get('AGENTOS_HEADLESS')!='1':raise ValueError('请在纯终端会话中操作或在桌面确认')

def organize(d):
    plan=photos.dispatch('photosPreview',d)
    months={r['path']:r['month'] for r in plan['rows']}
    seen=set()
    for path,month in d['month']+[(path,None) for path in d['skip']]:
        if path in seen or path not in months:raise ValueError('文件路径重复或不在预览中，请核对相对路径')
        seen.add(path)
        months[path]=month
    args=dict(token=plan['token'],months=list(months.values()))
    rows=photos.dispatch('photosPlan',args)
    summary={k:plan[k] for k in ('scope','zone','limited','skipped')}
    summary.update(kept=d['skip'],rows=rows)
    if d['kind']=='preview':return summary
    if not rows:raise ValueError('没有待移动的照片')
    h.show(h.dump(summary))
    if plan['limited'] or plan['skipped']:h.show('部分文件未列出，这次只处理清单内的照片。')
    h.confirm('按以上路径移动 '+str(len(rows))+' 张照片。','MOVE')
    return photos.dispatch('photosApply',dict(args,confirmed=rows,allow=True))

def confirm_undo(current,keep_both,defer):
    options={}
    if current.get('review'):options['review']=current['review']
    if defer:
        if current['state']!='partial' or keep_both:raise ValueError('只能暂存本次未完成的撤销')
        for r in current['recovery']:h.show(h.dump(r))
        h.confirm('保留这些记录，稍后再恢复。照片位置和内容保持不变。','LATER')
        options['defer']=True
    elif keep_both:
        choices=[r for r in current.get('recovery',[]) if 'alternate' in r]
        if not choices:raise ValueError('没有可改名恢复的照片，请检查记录或先执行普通撤销')
        for r in choices:h.show(h.dump(dict(source=r['target'],target=r['alternate'])))
        h.confirm('仅恢复以上重名照片，原位置的新文件会保留。','KEEP')
        options['alternates']=choices
    else:
        for r in current['rows']:h.show(h.dump(dict(source=r['target'],target=r['source'])))
        h.confirm('逐项移回原位置，重名或变更时停止覆盖。','UNDO')
    return options

def history(move):
    current=photos.dispatch('photosHistory',dict(move=move))
    if move:
        if not current:raise ValueError('请核对可撤销的整理编号')
        return current
    return dict(current=current,deferred=photos.dispatch('photosDeferred',{}))

def run(d,root):
    workspace.ROOT=root
    try:
        if d['kind'] in ('organize','undo'):require_terminal()
        if d['kind']=='history':result=history(d['id'])
        elif d['kind']=='undo':
            from pi_desktop import Desk
            current=history(d['id'])
            options=confirm_undo(current,d['keep_both'],d['defer'])
            result=Desk(None).undo(dict(move=d['id'],approved=True,**options))
        else:result=organize(d)
        print(h.dump(result))
        if d['kind']=='undo' and result.get('state') in ('partial','deferred') and not d.get('defer'):
            h.show('仍有照片待恢复，请检查清单。可用 agentos photos history 查看。')
            return 1
    except (h.Cancelled,KeyboardInterrupt,EOFError):
        h.show('已取消，未批准新的操作。')
        return 2
