"""Curated app registry. Every package, binary and web origin is shipped by the OS."""
import json,os,re,socket,tempfile
from pathlib import Path
from urllib.parse import quote_plus,urlsplit

BASE=Path('/opt/agentos')
PACKS=BASE/'packages'
SOCK='/run/agentos/apps.sock'
DB=Path('/lib/apk/db/installed')
ITEMS={}
def native(pkg,title,glyph,group,desc,aliases,command=None,offline=False,files=True):
    ITEMS[pkg]=dict(id=pkg,name=title,badge=glyph,category=group,summary=desc,aliases=aliases.split('|'),
                    kind='native',exe=command or pkg,offline=offline,files=files)
def web(key,title,glyph,group,desc,aliases,url,search=''):
    ITEMS[key]=dict(id=key,name=title,badge=glyph,category=group,summary=desc,aliases=aliases.split('|'),
                    kind='web',url='https://'+url,search='https://'+search if search else '')
native('galculator','计算器','±','工具','基础计算、科学计算和进制转换','计算器|科学计算器|calculator',offline=True,files=False)
native('geany','Geany','Ge','开发','编写代码和编辑文本','代码编辑器|文本编辑器|编辑器',offline=True)
native('libreoffice-writer','LibreOffice Writer','W','办公','编辑 Word 文档与导出 PDF','文字处理|办公文档|writer','lowriter')
native('libreoffice-calc','LibreOffice Calc','C','办公','编辑 Excel 表格，使用公式和图表','电子表格|表格编辑器|calc','localc')
native('libreoffice-impress','LibreOffice Impress','P','办公','制作幻灯片和编辑 PPT','幻灯片|演示文稿|impress','loimpress')
native('firefox','Firefox','Fx','工具','使用独立浏览器访问网站','火狐|火狐浏览器',files=False)
native('gimp','GIMP','Gi','创作','修图、调色和处理图层','修图软件|图片编辑器')
native('inkscape','Inkscape','In','创作','绘制矢量图和编辑 SVG','矢量绘图')
native('krita','Krita','Kr','创作','绘画与插画','画板|绘画软件')
native('vlc','VLC','V','影音','播放电影和本地音频','视频播放器|VLC播放器')
native('audacity','Audacity','Au','影音','剪辑和处理音频','音频编辑器|音频剪辑')
native('evince','Evince','PDF','办公','阅读 PDF，查找和打印','PDF阅读器')
native('thunderbird','Thunderbird','Tb','沟通','管理邮件和日历','邮件客户端|雷鸟',files=False)
native('telegram-desktop','Telegram','T','沟通','即时消息和群组','电报','Telegram',files=False)
web('tencent-docs','腾讯文档','文','办公','协同编辑文档、表格和在线表单','腾讯在线文档','docs.qq.com/')
web('kdocs','金山文档','金','办公','WPS 在线文档与云端协作','WPS|WPS在线|WPS云文档','www.kdocs.cn/')
web('feishu','飞书','飞','办公','云文档与团队工作台','飞书文档|lark cn','www.feishu.cn/drive/home/')
web('yuque','语雀','雀','办公','整理知识库和笔记','语雀文档','www.yuque.com/')
web('bilibili','哔哩哔哩','B','影音','搜索和观看视频','B站|哔站','www.bilibili.com/','search.bilibili.com/all?keyword=')
web('netease','网易云音乐','云','影音','搜索歌曲和歌单','网易云','music.163.com/','music.163.com/#/search/m/?s=')
web('qqmail','QQ 邮箱','邮','沟通','收发邮件和管理联系人','QQ邮箱|腾讯邮箱','mail.qq.com/')
web('baidu','百度','度','工具','中文网页搜索','百度搜索','www.baidu.com/','www.baidu.com/s?wd=')
web('amap','高德地图','高','工具','查找地点和路线','高德','www.amap.com/','www.amap.com/search?query=')
web('zhihu','知乎','知','工具','查找问题与经验','知乎搜索','www.zhihu.com/','www.zhihu.com/search?type=content&q=')
web('gitee','Gitee','G','开发','浏览国内开源项目','码云','gitee.com/','search.gitee.com/?q=')
web('github','GitHub','GH','开发','搜索项目和查看代码','github搜索','github.com/','github.com/search?type=repositories&q=')
web('vscode','VS Code Web','<>','开发','在线编辑代码','vscode网页版|VS Code','vscode.dev/')
web('notion','Notion','N','办公','在线笔记和协作空间','notion笔记','www.notion.so/')
web('google-docs','Google Docs','D','办公','写作和共享文档','谷歌文档','docs.google.com/document/')
web('google-sheets','Google Sheets','S','办公','在线表格与数据分析','谷歌表格','docs.google.com/spreadsheets/')
web('gmail','Gmail','M','沟通','收发邮件','谷歌邮箱','mail.google.com/')
web('google','Google','G','工具','网页搜索','谷歌|谷歌搜索','www.google.com/','www.google.com/search?q=')
web('youtube','YouTube','▶','影音','搜索视频和频道','油管','www.youtube.com/','www.youtube.com/results?search_query=')
web('photopea','Photopea','Ph','创作','在线图片和 PSD 编辑','在线修图','www.photopea.com/')
web('excalidraw','Excalidraw','✎','创作','在线白板，绘制流程图','白板|流程图','excalidraw.com/')
web('deepl','DeepL','De','工具','多语言翻译','翻译工具','www.deepl.com/translator')

def item(key):
    if not isinstance(key,str) or key not in ITEMS:raise ValueError('未收录该应用')
    return ITEMS[key]

def version_map():
    try:db=DB.read_text(errors='replace')
    except OSError:return {}
    return dict(re.findall(r'^P:([^\n]+)\nV:([^\n]+)',db,re.M))

def profile(key):
    item(key)
    return Path.home()/'.local/share/agentos/webapps'/key

def shortcut(key):
    item(key)
    return Path.home()/'.local/share/applications'/('agentos-'+key+'.desktop')

def register(key,enable):
    app=item(key)
    if app['kind']!='web':raise ValueError('不是网页应用')
    path=shortcut(key)
    if not enable:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,delete=False) as f:
        f.write('[Desktop Entry]\nType=Application\nName='+app['name']+'\nExec=/usr/local/bin/agentos apps open '+key+'\nTerminal=false\nCategories=Network;\n')
    Path(f.name).replace(path)

def listing():
    import instances
    versions=version_map()
    result=[]
    for key,a in ITEMS.items():
        ver=versions.get(key,'') if a['kind']=='native' else ('Web' if shortcut(key).is_file() else '')
        result.append(dict(a,installed=bool(ver),version=ver,multi=instances.supported(key)))
    return dict(items=result,owner=os.getuid()==1000)

def target(key,query=''):
    a=item(key)
    if a['kind']!='web':raise ValueError('需要网页应用')
    if not query:return a['url']
    if not a['search'] or not isinstance(query,str) or len(query)>500:raise ValueError('不支持此搜索')
    return a['search']+quote_plus(query)

OCR_KEY='receipt-ocr'
OCR_PACKAGES=('tesseract-ocr','tesseract-ocr-data-chi_sim','tesseract-ocr-data-eng')

def rpc(op,key):
    if key!=OCR_KEY:item(key)
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(6);s.connect(SOCK)
        s.sendall(json.dumps(dict(op=op,key=key)).encode()+b'\n')
        data=json.loads(s.makefile('rb').readline(4096))
        if data.get('error'):raise ValueError(data['error'])
        return data

def manage(op,d):
    if op=='apps':return listing()
    key=d['key']
    app=item(key)
    if op=='appProgress':return rpc('status',key)
    action=d['action']
    if action not in ('install','update','remove'):raise ValueError('无效的操作')
    if app['kind']=='web':
        register(key,action!='remove')
        return dict(state='done',message='已移除入口，保留网站数据' if action=='remove' else '已添加到我的应用')
    return rpc(action,key)
