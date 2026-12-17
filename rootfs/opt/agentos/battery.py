"""System batteries only. Read the Linux power_supply ABI without a daemon."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

SYS=Path('/sys')

def field(path):
    try:return path.read_text(encoding='ascii').strip()
    except (OSError,UnicodeError):return ''

def number(path):
    value=field(path)
    return int(value) if 0<len(value)<=16 and value.isdecimal() else None

def ratio(pack,unit):
    now,full=(number(pack/(unit+'_'+k)) for k in ('now','full'))
    if now is None or not full or now>full*1.1:return None
    return min(now,full),full

@dataclass(frozen=True)
class Reading:
    percent:int|None
    status:str
    approximate:bool=False

    @property
    def label(self):
        return ('≈' if self.approximate else '')+str(self.percent)+'%' if self.percent is not None else '—'
    @property
    def description(self):
        n='电量未知' if self.percent is None else '电量 '+self.label
        return n+(' · '+self.status if self.status else '')

def read(sys=None):
    packs=[]
    for p in sorted(((sys or SYS)/'class/power_supply').glob('*')):
        if field(p/'type')!='Battery' or field(p/'scope')=='Device' or field(p/'present')=='0':continue
        level=number(p/'capacity')
        energy,charge=ratio(p,'energy'),ratio(p,'charge')
        if level is None or level>100:
            amount=energy or charge
            level=round(100*amount[0]/amount[1]) if amount else None
        packs.append((level,field(p/'status'),energy,charge))
    if not packs:return None
    states={p[1] for p in packs}
    state=('正在充电' if 'Charging' in states else '使用电池' if 'Discharging' in states else
           '已充满' if states=={'Full'} else '未充电' if 'Not charging' in states else '')
    if len(packs)==1:return Reading(packs[0][0],state)
    # Add like quantities only. Charge at different voltages is not comparable.
    if all(p[2] for p in packs):
        return Reading(round(100*sum(p[2][0] for p in packs)/sum(p[2][1] for p in packs)),state)
    levels=[p[0] for p in packs if p[0] is not None]
    if len(levels)!=len(packs):return Reading(None,state)
    return Reading(round(sum(levels)/len(levels)),state,True)

@lru_cache(maxsize=64)
def glyph(reading,dark):
    from gi.repository import GdkPixbuf
    outline='#edf2ff' if dark else '#303d55'
    level=reading.percent
    charging=reading.status=='正在充电'
    fill=('#48e2ac' if dark else '#078354') if charging else (
        ('#ff8893' if dark else '#cf2741') if level is not None and level<=15 else outline)
    bar='' if not level else f'<rect x="3" y="4" width="{max(1,level*.16):.2f}" height="8" rx="1.5" fill="{fill}"/>'
    bolt=''
    if charging:
        bolt=f'<path d="M12 1 7 9h4l-1 6 5-8h-4z" stroke="{fill}" stroke-width="2.2" stroke-linejoin="round" fill="{fill}"/><path d="M12 1 7 9h4l-1 6 5-8h-4z" fill="#fff" stroke="white" stroke-width=".7" stroke-linejoin="round"/>'
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="25" height="16" viewBox="0 0 25 16"><rect x="1" y="2" width="20" height="12" rx="3" stroke="{outline}" stroke-width="1.5" stroke-opacity=".76" fill="none"/><path d="M23.5 6.3v3.4" stroke="{outline}" stroke-linecap="round" stroke-width="1.8"/>{bar}{bolt}</svg>'
    loader=GdkPixbuf.PixbufLoader.new_with_type('svg')
    loader.write(svg.encode())
    loader.close()
    return loader.get_pixbuf()
