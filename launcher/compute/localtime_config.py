"""Per-account local time. Only accept known zoneinfo names, never POSIX strings or arbitrary paths."""
import datetime as dt
from functools import lru_cache
import os,tempfile,time
from pathlib import Path
from zoneinfo import ZoneInfo
ZONE_ROOT=Path('/usr/share/zoneinfo')
NAMES={'UTC':'协调世界时','Asia/Shanghai':'北京 · 上海','Asia/Hong_Kong':'香港','Asia/Taipei':'台北','Asia/Tokyo':'东京',
       'Asia/Seoul':'首尔','Asia/Singapore':'新加坡','Asia/Kolkata':'新德里','Asia/Dubai':'迪拜','Asia/Bangkok':'曼谷',
       'Asia/Kathmandu':'加德满都','Europe/London':'伦敦','Europe/Paris':'巴黎','Europe/Berlin':'柏林',
       'America/Los_Angeles':'洛杉矶 · 旧金山','America/Denver':'丹佛','America/Chicago':'芝加哥','America/New_York':'纽约',
       'America/Toronto':'多伦多','America/Vancouver':'温哥华','America/Sao_Paulo':'圣保罗','Australia/Sydney':'悉尼',
       'Pacific/Auckland':'奥克兰','Africa/Cairo':'开罗','Africa/Johannesburg':'约翰内斯堡'}
@lru_cache(maxsize=1)
def choices():
    try:rows=(ZONE_ROOT/'zone.tab').read_text().splitlines()
    except OSError:rows=[]
    keys=list(NAMES)+[line.split('\t')[2] for line in rows if line and not line.startswith('#') and line.count('\t')>=2]
    return {k:NAMES.get(k,k.split('/')[-1].replace('_',' ')) for k in keys if k=='UTC' or (ZONE_ROOT/k).is_file()}

def validate(value):
    if not isinstance(value,str) or value not in choices():raise ValueError('未知时区，请在「日期与时间」中选择城市')
    return value

def path():return Path.home()/'.config/agentos/timezone'
def current():
    try:return validate(path().read_text(encoding='ascii').strip())
    except (OSError,ValueError):return 'UTC'

def report(value=None,epoch=None):
    name=current() if value is None else validate(value)
    if name=='UTC':tz=dt.timezone.utc
    else:
        with (ZONE_ROOT/name).open('rb') as stream:tz=ZoneInfo.from_file(stream,key=name)
    local=dt.datetime.fromtimestamp(time.time() if epoch is None else epoch,tz)
    off=local.strftime('%z')
    return dict(zone=name,city=choices()[name],offset='UTC'+off[:3]+':'+off[3:],date=local.strftime('%Y-%m-%d'),
                clock=local.strftime('%H:%M:%S'),stamp=local.strftime('%Y-%m-%d %H%M%S-%f')[:-3])

def apply(value):
    os.environ['TZ']=validate(value)
    time.tzset()

def change(value):
    validate(value)
    result=report(value)
    file=path()
    file.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=file.parent,delete=False) as tmp:
        tmp.write((value+'\n').encode('ascii'))
        tmp.flush();os.fsync(tmp.fileno())
    try:Path(tmp.name).replace(file)
    finally:Path(tmp.name).unlink(missing_ok=True)
    apply(value)
    return result
