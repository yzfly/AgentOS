"""Public, versioned desktop actions. Validate at the session boundary, even for direct socket clients."""
from pathlib import Path
import json
from catalog import proxy

def capabilities():
    layouts=json.loads((Path(__file__).parent/'dianmo/layouts.json').read_text())
    return {
        'hardware':[], 'hardware-action':'JSON', 'state':[], 'mode':['chat','window'], 'theme':['light','dark','system'],
        'timezone':'IANA zone', 'web-search':'TEXT', 'search-brief':'TEXT', 'search-tool':'TEXT', 'compare':'TEXT', 'compare-page':[], 'comparisons':[], 'comparison-guide':[], 'panel':['back','compare','clock','setup','center','home','models','compute','voice','net','display','bluetooth','sound','appearance','account','system','files','media','store','instances','android','tools','terminal','guide','search','activity','new','agent'],
        'template':['budget','minutes','weekly'], 'note':'TEXT', 'language':list(layouts),
        'keyboard':['show','hide'], 'speech':['whisper','qwen'], 'autoread':['on','off'],
        'dictation':['start','finish','cancel'], 'speak':'TEXT', 'silence':[], 'voice-check':[], 'gpu-check':[],
        'chat-model':['0.6b','0.8b','2b','4b','qwen3-4b'],
        'download':['chat','chat35-0.8b','chat35-2b','chat35-4b','chat-4b','whisper','qwen','tts'], 'model':['local','connect'],
        'model-idle':['0','1','5','15','30'], 'model-sleep':[],
        'compute':['auto','cpu','cuda','vulkan'], 'accelerator':['cuda','vulkan'], 'voice-gpu':['on','off'],
        'proxy':'system | direct | claw | http://host:port | socks5://host:port',
        'system-proxy':'off | http://host:port | socks5://host:port',
        'browser':['resume','hide','back','forward','reload','stop','close'], 'native':['resume','next','close','back'], 'session':['switch','shutdown'],
        'playback':['pause','resume','restart','status'],'seek':'0..31536000','find-local':'TEXT','expenses':'TEXT', 'volume':'0..100'
    }

def validate(name,value):
    if not isinstance(name,str) or not isinstance(value,str):raise ValueError('参数格式错误')
    choices=capabilities().get(name)
    if choices is None:raise ValueError('未知操作，请运行 agentos capabilities')
    if isinstance(choices,list):
        if value not in (choices or ['']):raise ValueError('参数应为 '+' / '.join(choices))
    elif name=='hardware-action':
        if len(value)>800:raise ValueError('参数过长')
        obj=json.loads(value)
        if not isinstance(obj,dict) or obj.get('action') not in ('level','mute','select','brightness','up','down','dhcp','scan','bt-power','bt-scan','bt-pair','bt-remove','bt-connect','bt-disconnect','probe','display'):
            raise ValueError('请在设备设置中操作')
        if set(obj)-{'action','name','kind','path','value','mode','rate','rotate','off'}:raise ValueError('无效设备参数')
        if not all(type(v) in (str,int,bool) for v in obj.values()):raise ValueError('参数格式错误')
    elif name in ('search-brief','search-tool','web-search'):
        from web_search import query_options
        value=query_options(value)[0]
    elif name=='timezone':
        import localtime_config
        localtime_config.validate(value)
    elif name in ('proxy','system-proxy'):
        if not value:raise ValueError(choices)
        if value not in (('direct','system','claw') if name=='proxy' else ('off',)):
            value=proxy(value)
    elif name=='seek':
        if not value.isascii() or not value.isdecimal() or len(value)>8 or int(value)>31536000:raise ValueError(choices)
        value=str(int(value))
    elif name=='volume':
        if not value.isdecimal() or not 0<=int(value)<=100:raise ValueError(choices)
        value=str(int(value))
    elif not value.strip() or len(value)>1000:raise ValueError('请输入 1 至 1000 个字符')
    return dict(op='control',name=name,value=value)
