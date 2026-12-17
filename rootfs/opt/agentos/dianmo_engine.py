"""Offline dictionary provider and GTK client for the Dianmo Rust controller."""
import json, os, select, sqlite3, subprocess, unicodedata
from pathlib import Path

BASE=Path(__file__).resolve().parent/'dianmo'
LAYOUTS=json.loads((BASE/'layouts.json').read_text())
COMPOSING=('zh','t9','jp','kr')
KANA={}
for prefix,row in zip(' kstnhmrywgzdbpv',('あいうえお','かきくけこ','さしすせそ','たちつてと','なにぬねの','はひふへほ','まみむめも','らりるれろ','やいゆえよ','わゐうゑを','がぎぐげご','ざじずぜぞ','だぢづでど','ばびぶべぼ','ぱぴぷぺぽ','ゔゔゔゔゔ')):
    for vowel,kana in zip('aiueo',row):
        KANA[prefix.strip()+vowel]=kana
for prefix,lead in zip(('ky','sh','sy','ch','ty','ny','hy','my','ry','gy','j','zy','by','py'),'きししちちにひみりぎじじびぴ'):
    for vowel,small in zip('auo','ゃゅょ'):KANA[prefix+vowel]=lead+small
KANA.update(shi='し',chi='ち',tsu='つ',fu='ふ',ji='じ',sha='しゃ',she='しぇ',cha='ちゃ',
            fa='ふぁ',fi='ふぃ',fe='ふぇ',fo='ふぉ',xtu='っ',ltu='っ',nn='ん',wi='うぃ',we='うぇ')

def kana(raw):
    text=''
    while raw:
        if len(raw)>1 and raw[0]==raw[1] and raw[0] not in 'aiueon':
            text+='っ';raw=raw[1:];continue
        if raw.startswith('n') and (len(raw)==1 or raw[1] not in 'aiueoy'):
            n=2 if raw.startswith("n'") or raw=='nn' else 1
            text+='ん';raw=raw[n:];continue
        for n in (3,2,1):
            if raw[:n] in KANA:
                text+=KANA[raw[:n]];raw=raw[n:];break
        else:
            text+=raw[0];raw=raw[1:]
    return text

# Two-set Hangul. Look ahead before treating a consonant as a syllable final.
INITIAL='rRseEfaqQtTdwWczxvg'
MEDIAL='k o i O j p u P h hk ho hl y n nj np nl b m ml l'.split()
FINAL=['']+'r R rt s sw sg e f fr fa fq ft fx fv fg a q qt t T d w c z x v g'.split()
JAMO=dict(zip(INITIAL,'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ'))
JAMO.update({k:chr(0x314f+i) for i,k in enumerate(MEDIAL)})
def hangul(raw):
    text=''
    while raw:
        first=raw[0];raw=raw[1:]
        if first not in INITIAL or not raw or raw[0] not in MEDIAL:
            text+=JAMO.get(first,first);continue
        mid=raw[:2] if raw[:2] in MEDIAL else raw[0]
        raw=raw[len(mid):]
        end=''
        for n in (2,1):
            if len(raw)>=n and raw[:n] in FINAL and raw[n:n+1] not in MEDIAL:
                end=raw[:n];raw=raw[n:];break
        text+=chr(0xac00+((INITIAL.index(first)*21+MEDIAL.index(mid))*28+FINAL.index(end)))
    return text

class Controller:
    def __init__(self,runner=None):
        self.worker=None
        self.runner=runner or []
        self.db=None
        self.code='us'
        self.reset()
    def reset(self):
        self.preedit=''
        self.words=[]
        self.page=0
        self.accent=''
    def close(self):
        if self.worker:
            p=self.worker;self.worker=None
            p.stdin.close()
            try:p.wait(1)
            except subprocess.TimeoutExpired:p.kill();p.wait()
            p.stdout.close()
        if self.db:self.db.close();self.db=None
        self.reset()
    def language(self,code):
        if code not in LAYOUTS:raise ValueError(code)
        self.code=code
        self.reset()
        if self.worker:self.command('t9' if code=='t9' else 'abc')
    def clear(self):
        if self.preedit and self.worker:self.command('clear')
        self.reset()
    def lookup(self,key):
        if not self.db:self.db=sqlite3.connect((BASE/'lexicon.sqlite').as_uri()+'?mode=ro&immutable=1',uri=True)
        row=self.db.execute('select words from lex where key=?',(key,)).fetchone()
        return row[0].split('\t') if row else []
    def suggest(self,raw):
        if self.code=='kr':
            k=hangul(raw)
            return k,[(len(raw),k)]
        if self.code=='jp':
            k=kana(raw)
            kat=''.join(chr(ord(c)+96) if 'ぁ'<=c<='ゖ' else c for c in k)
            return k,[(len(raw),w) for w in dict.fromkeys([k,kat,*self.lookup(k)])]
        # Full words outrank shorter prefixes. Keep the unconverted tail on partial picks.
        choices=[]
        for n in range(min(len(raw),32),0,-1):
            if raw[n-1]=="'":continue
            key=raw[:n].replace("'","")
            words=self.lookup(key)
            size=n+(raw[n:n+1]=="'")
            choices.extend((size,w) for w in words[:36])
            if len(choices)>=90:break
        return raw,choices
    def command(self,cmd):
        if not self.worker:
            self.worker=subprocess.Popen([*self.runner,str(BASE/'dianmo-linux')],stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,text=True,encoding='utf-8',bufsize=1)
            if self.code=='t9':self.command('t9')
        p=self.worker
        try:
            while True:
                p.stdin.write(cmd+'\n');p.stdin.flush()
                if not select.select([p.stdout],[],[],3)[0]:raise TimeoutError('点墨未响应')
                row=p.stdout.readline().rstrip('\n').split('\t')
                if row[0]=='?':
                    title,choices=self.suggest(row[1])
                    cmd='\t'.join([title,*(str(n)+':'+text for n,text in choices)])
                    continue
                if row[0]!='=':raise OSError('点墨输入进程已退出')
                self.preedit,self.words,self.page=row[3],row[4:],0
                return row[1],row[2]
        except (OSError,sqlite3.Error):
            self.close()
            raise
    def key(self,k):
        if k=='clear':self.clear();return '',''
        if k.startswith('dead'):
            self.accent=k[4:];return '',''
        if self.accent:
            a=self.accent;self.accent=''
            if k=='back':return '',''
            if k=='space':return '◌'+a,''
            if len(k)==1:return unicodedata.normalize('NFC',k+a),''
        if k in ('back','space','enter') or k.startswith('pick '):
            if self.preedit:return self.command(k)
            return {'back':('','Backspace'),'space':(' ',''),'enter':('','Enter')}.get(k,('',''))
        if self.code in COMPOSING:
            if self.code=='kr' and k not in 'REQTWOP':k=k.lower()
            if (self.code=='t9' and k in '23456789') or (self.code!='t9' and k.isascii() and (k.islower() or self.code=='kr' and k.isupper())) or (k=="'" and self.preedit):
                return self.command(k)
            if self.code in ('zh','t9') and k.isascii() and not k.isalpha():return self.command(k)
            if self.preedit:return self.command('text '+k)
        return k,''
