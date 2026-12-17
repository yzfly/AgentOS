"""Exercise the ticket store without starting the desktop or making any network requests."""
import json,os,sys,concurrent.futures
from pathlib import Path
sys.path.insert(0,str(Path('rootfs/opt/agentos').resolve()))
if os.environ.get('SEARCH_TEST_SOURCE'):sys.path.insert(0,os.environ['SEARCH_TEST_SOURCE'])
from web_search import Briefs
now=[0.]
b=Briefs(lambda:now[0])
def encode(hits,**extra):
    return json.dumps(dict(result=dict(results=hits,**extra)),ensure_ascii=False)
row=dict(title='Heading',domain='spoof.example.org',url='https://docs.example.org/a#fragment',snippet='摘要',engine='360',query='hidden')
good=encode([row],query='must-not-leak',secret='must-not-leak')
a=b.begin()
assert b.take(a)=='pending'
try:b.begin()
except ValueError:pass
else:raise AssertionError('overlapping request')
assert b.finish(a,good) and not b.finish(a,good)
assert b.take('brief-000')=='unknown'
out=json.loads(b.take(a))
assert out==dict(result=dict(snippetOnly=True,untrusted=True,results=[dict(engine='360',domain='docs.example.org',url='https://docs.example.org/a',title='Heading',snippet='摘要')]))
assert b.take(a)=='unknown'
print('BRIEF_SINGLE_USE_ALLOWLIST_OK')
for bad in ['invalid',[],None,'{}',encode([]),encode([row]*9),encode([dict(row,engine='auto')]),encode([dict(row,url='https://127.0.0.1/a')]),encode([dict(row,url='https://user@host.org/a')]),encode([dict(row,snippet='字'*450)]*6)]:
    k=b.begin()
    assert not b.finish(k,bad)
    assert b.take(k)=='cancelled' and b.take(k)=='unknown'
for message in ['cancelled','{"result":"busy"}']:
    k=b.begin();b.finish(k,message)
    assert b.take(k)==message and b.take(k)=='unknown'
print('BRIEF_INVALID_AND_REFUSED_NO_DATA_OK')
k=b.begin()
now[0]+=180
assert not b.finish(k,good) and b.take(k)=='unknown'
k=b.begin();assert b.finish(k,good)
now[0]+=60
assert b.take(k)=='unknown'
for i in range(8):
    assert b.finish(b.begin(),good)
try:b.begin()
except ValueError:pass
else:raise AssertionError('missing bound')
now[0]+=61
assert b.expire() and not b.entries
k=b.begin();b.finish(k,good)
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    replies=list(pool.map(b.take,[k]*12))
assert replies.count('unknown')==11 and len(b.entries)==0
print('BRIEF_EXPIRY_CAP_RACE_12_READS_ONE_RETURN_OK')
