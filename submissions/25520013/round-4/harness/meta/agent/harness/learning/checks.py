from pathlib import Path
import sys,json,time,runpy,statistics,math,re
import runner
sys.path.insert(0,str(runner.M))
import measure as m
now=int(time.time())
s='G00000000/A'
u={'sku':s[:-2],'grade':'A','unit':'x','cost':1,'kind':'goods'}
paid={'x':dict(u,ts=now-3600,amount=300,order='1',buyer='buyer')}
spans=[(now-7200,now-3600,s,'x',1,True),(now-900,now,s,'y',1,True)]
f,interval=m.model(now,spans,paid,{'x':u},{s:1})
assert f[s]['hours']==1.25 and f[s]['n']==1
assert all(x['low']<=x['mid'] for x in f.values())
a=runner.run()
obs=a['info']
mem=a['memory']
assert all(now-7*m.DAY<r['ts']<=now+4 for v in mem['visits'].values() for r in v)
orders=[r['order'] for v in mem['visits'].values() for r in v if r.get('paid')]
assert len(set(orders))==len(orders)==len(mem['settled'])
assert len({(e['id'],e['kind']) for e in a['events']})==len(a['events'])
print('elapsed',a['total_ms'],'orders',len(orders),'context/outcome',len(a['events']))
allocated=sum(v.get('storage_alloc',0) for v in mem['stats'].values())
actual=sum(r['storage'] or 0 for r in mem['charges'])
print('storage',allocated,actual,'unknown',sum(r['storage'] is None for r in mem['charges']))
assert allocated<=actual+0.01
base=runner.A/'toolsrc/look/logic.py'
if len(sys.argv)>1:
    v=runpy.run_path(sys.argv[1]+'/look/logic.py')
else:
    v=runpy.run_path(str(base))
    exec(Path('view.py').read_text(),v)
view=v['learned_view']
snapshot=v['learning_snapshot']
snapshot.__globals__['read']=lambda path,default:obs
stock=list(json.loads(runner.INPUTS['stock'].read_bytes())['units'].values())
prices=json.loads(runner.INPUTS['prices'].read_bytes())
ready=v['sellable_units'](stock,json.loads(runner.INPUTS['reserved'].read_bytes()),now)
assert not snapshot(obs['expires'],ready,prices)
assert not snapshot(obs['ts'],ready[:-1],prices)
print('valid state',bool(snapshot(obs['ts'],ready,prices)))
assert snapshot(obs['ts'],ready,prices)
examples=[]
length=[]
for r in m.rows(runner.INPUTS['react'],6000000):
    if r.get('action')!='look' or r.get('ts',0)<now-86400: continue
    try: raw=json.loads(r.get('observation'))['result']
    except Exception:continue
    if not isinstance(raw,str) or ('마감 전 재고' not in raw and '마지막 매입' not in raw):continue
    screen=view(raw,obs,now,'지금 열림' in raw,100,[dict(sku='G159be1f8',grade='C',held=11)])
    assert len(screen)<=len(raw)
    assert [l.split(' → ')[-1] for l in raw.splitlines() if ' → ' in l]==[l.split(' → ')[-1] for l in screen.splitlines() if ' → ' in l]
    length.append((len(raw),len(screen)))
    if '유사 ' in screen: examples.append(screen)
assert examples
print('screen/pairs',len(length),len(examples),'max change',max(b-a for a,b in length))
print(examples[-1])
