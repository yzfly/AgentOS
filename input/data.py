"""Build offline layout and dictionary assets from signed-distro sources."""
import ctypes as c, sqlite3, json, shutil, collections, re
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing
dest=Path('build/dianmo/data')
dest.mkdir(exist_ok=True,parents=True)
src=Path('.cache/input')
for name in ('fonts-noto-core','skkdic','rime-data-pinyin-simp'):
    shutil.copy(src/name/'usr/share/doc'/name/'copyright',dest/(name+'.LICENSE'))
for name in ('Apache-2.0','GPL-2'):
    shutil.copy(Path('/usr/share/common-licenses')/name,dest/name)
shutil.copy('/usr/share/doc/xkb-data/copyright',dest/'xkb.LICENSE')
shutil.copy('input/vendor/LICENSE',dest/'Dianmo.LICENSE')
shutil.copy('input/vendor/ORIGIN',dest/'Dianmo.ORIGIN')
fonts=Path('build/dianmo/fonts')
fonts.mkdir(exist_ok=True)
for weight in ('Regular','Bold'):
    name='NotoSans-'+weight+'.ttf'
    shutil.copy(src/'fonts-noto-core/usr/share/fonts/truetype/noto'/name,fonts/name)
for face in 'Devanagari Bengali Tamil Telugu Thai Arabic'.split():
    name='NotoSans'+face+'-Regular.ttf'
    shutil.copy(src/'fonts-noto-core/usr/share/fonts/truetype/noto'/name,fonts/name)
languages={'us':'English','zh':'中文 · 全拼','t9':'中文 · 九宫格','jp':'日本語','kr':'한국어',
 'de':'Deutsch','fr':'Français','es':'Español','it':'Italiano','br':'Português','ru':'Русский','ua':'Українська',
 'ara':'العربية','ir':'فارسی','il':'עברית','in':'हिन्दी','bd':'বাংলা','th':'ไทย','vn':'Tiếng Việt','tr':'Türkçe',
 'pl':'Polski','gr':'Ελληνικά','se':'Svenska','nl':'Nederlands','id':'Indonesia','my':'Melayu','no':'Norsk',
 'dk':'Dansk','fi':'Suomi','cz':'Čeština','ro':'Română','ta':'தமிழ்','te':'తెలుగు'}
lib=c.CDLL('libxkbcommon.so.0')
P=c.c_void_p
U=c.c_uint
class Names(c.Structure):
    _fields_=[(key,c.c_char_p) for key in ['rules','model','layout','variant','options']]
def fn(n,rest,*args):
    f=getattr(lib,'xkb_'+n);f.restype=rest;f.argtypes=args;return f
ctx=fn('context_new',P,U)(0)
keymap=fn('keymap_new_from_names',P,P,c.POINTER(Names),U)
syms=fn('keymap_key_get_syms_by_level',c.c_int,P,U,U,U,c.POINTER(c.POINTER(U)))
unicode_key=fn('keysym_to_utf32',U,U)
dead=dict(zip(range(0xfe50,0xfe5d),'̧̨̀́̂̃̄̆̇̈̊̋̌'))
def key(k,l):
    out=c.POINTER(U)()
    if syms(km,k,0,l,c.byref(out))!=1:return ''
    symbol=out[0]
    u=unicode_key(symbol)
    return chr(u) if u>=32 else ('dead'+dead[symbol] if symbol in dead else '')
layouts={}
for code,label in languages.items():
    layout={'zh':'us','t9':'us','jp':'us','kr':'us','id':'us','my':'us','ta':'in','te':'in'}.get(code,code)
    variant={'ta':'tam','te':'tel','nl':'','in':'','br':'','fr':''}.get(code,'')
    km=keymap(ctx,c.byref(Names(None,b'pc105',layout.encode(),variant.encode(),None)),0)
    assert km,code
    keys={k:[key(k,l) for l in range(4)] for k in [*range(10,22),*range(24,36),*range(38,50),*range(51,62),94]}
    layouts[code]={'title':label,'keys':keys}
    fn('keymap_unref',None,P)(km)
(dest/'layouts.json').write_text(json.dumps(layouts,ensure_ascii=False))
# A fresh file keeps SQLite change counters independent of prior builds.
# Replace the existing dictionary only after a complete, readable build.
def populate(db):
    db.execute('create table lex (key text primary key, words text) without rowid')
    group=collections.defaultdict(list)
    digits=str.maketrans('abcdefghijklmnopqrstuvwxyz','22233344455566677778889999')
    for row in (src/'rime-data-pinyin-simp/usr/share/rime-data/pinyin_simp.dict.yaml').read_text().splitlines():
        cols=row.split('\t')
        if len(cols)!=3:continue
        word,spell,freq=cols
        key=spell.replace(' ','')
        if not re.fullmatch('[a-z]+',key):continue
        for k in [key,key.translate(digits)]:
            group[k].append((int(freq),word))
    for key,word in [('nihao','你好'),('shurufa','输入法'),('dianmo','点墨'),('zhineng','智能'),('nihaoshijie','你好世界'),('zhuomian','桌面')]:
        for k in [key,key.translate(digits)]:group[k].append((999999,word))
    for k,items in group.items():
        words=list(dict.fromkeys(w for _,w in sorted(items,reverse=True)))[:90]
        db.execute('insert into lex values(?,?)',(k,'\t'.join(words)))
    for row in (src/'skkdic/usr/share/skk/SKK-JISYO.L').read_text('euc_jp',errors='ignore').splitlines():
        key,_,s=row.partition(' /')
        if not re.fullmatch('[ぁ-んー]+',key):continue
        words=[w.split(';')[0] for w in s.split('/') if w and not w.startswith('(')]
        if words:db.execute('insert or ignore into lex values(?,?)',(key,'\t'.join(words[:40])))

with TemporaryDirectory(dir=dest) as scratch:
    generated=Path(scratch)/'lexicon.sqlite'
    with closing(sqlite3.connect(generated)) as db:
        populate(db)
        db.commit()
        if db.execute('pragma integrity_check').fetchall()!=[('ok',)]:
            raise ValueError('Dictionary integrity check failed')
        count=db.execute('select count(*) from lex').fetchone()[0]
        if not count:
            raise ValueError('No dictionary entries')
    generated.replace(dest/'lexicon.sqlite')
print('layouts',len(layouts),'lexicon keys',count)
