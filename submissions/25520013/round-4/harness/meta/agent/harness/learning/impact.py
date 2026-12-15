from runner import C,INPUTS,M,D
from pathlib import Path
import time,json,collections,statistics,re
def rows(name):
    path=INPUTS[name] if name in INPUTS else C/(name+'.jsonl')
    if path.exists():
        with path.open() as f:
            for line in f:
                try: yield json.loads(line)
                except ValueError: continue
cut=1797067877
end=min(time.time(),cut+10800)
width=end-cut
def render(ts):return time.strftime('%H:%M:%S',time.localtime(ts))
def body(a):
    try: return str(json.loads(a.get('observation','{}')).get('result',''))
    except Exception:return ''
sales=json.load(open(C/'memory.json'))['settled']
hist=json.load(open(D/'customer_book.json'))['hist']
demand=[a for a in rows('demand') if a.get('ts',0)>cut-10800]
actions=[a for a in rows('react') if cut-10800<=a.get('ts',0)<end]
cases=collections.Counter()
views=[]
visits=[]
price_effects=set()
exposures=[]
failed=[]
last_failure=None
matched=0
next_action=False
same_next=0
for a in actions:
    t=a['ts']
    if t<cut:continue
    text=body(a)
    tool=a.get('action')
    if tool=='look':
        last_failure=None
        views.append(t)
        next_action=False
        for line in text.splitlines():
            if line.startswith('유사 '):
                cases['shown']+=1
                f=re.search(r'([a-z_]+) 오류',line)
                if f:
                    last_failure=f[1]
                    cases['failure']+=1
                    next_action=True
            if line.startswith('단골≈'):
                name=line.split()[1]
                visits.append((t,name))
            if '유지/변경 매출' in line: price_effects.add(line.split()[0])
            found=re.match(r'(결품 수요|잔량 위험|게시 재고차|미응 재고) (G[a-z0-9]+)',line)
            if found: exposures.append((t,*found.groups()))
        continue
    if tool=='sleep':
        last_failure=None
    if text.startswith('FAIL:') or '"ok": false' in str(a.get('observation')):
        failed.append((render(t),tool,a.get('args',{}).get('mode'),last_failure))
        if tool==last_failure:
            matched+=1
            if next_action:same_next+=1
    next_action=False
print('time',render(cut),render(end),'look',len(views),'cases',cases,'same-tool fail until sleep',matched,'immediate',same_next,failed)
returned=0
buyers=0
for t,name in visits:
    returned+=any(t<x['ts']<end and x.get('from')==name for x in demand)
    buyers+=any(t<x['ts']<end and x.get('buyer')==name for x in sales)
print('regular displays',len(visits),'unique',len(set(name for t,name in visits)),'inquiry',returned,'purchase',buyers)
print('price contrasts',len(price_effects))
print('advice raw exposures',len(exposures))
analyses=[a for a in rows('analyses') if a['ts']<end]
seen=set()
invalid=set()
timing=list(rows('timing'))
for a in analyses:
    for t,label,sku in exposures:
        if a['ts']<=t<a['expires']: seen.add(a['window'])
    if any(a['ts']<x['ts']<a['expires'] and x['version']!=a['version'] for x in timing):invalid.add(a['window'])
expired={a['window'] for a in analyses if a['expires']<=end}-seen
print('generated batches',len(analyses),'shown batches',len(seen),'unshown expired',len(expired),'of which changed state',len(expired&invalid))
print('recommendation milliseconds',statistics.median(a['ms'] for a in analyses),max(a['ms'] for a in analyses))
print('stage timings',[(render(r['restarted_at']),r['version']) for r in json.load(open(M.parent/'deploys.json')) if r.get('restarted_at',0)>=cut])
for horizon in [1200,10800]:
    errors=[r for r in rows('errors') if r['horizon']==horizon and cut<=r['ts']<end and r['ts']+horizon<=end+90]
    ae=[abs(x) for r in errors for x in r['error'].values()]
    print('errors',horizon,'windows',len(errors),'n',len(ae),'MAE',statistics.mean(ae) if ae else None)
book=[r for r in rows('book') if isinstance(r.get('bought'),list) and isinstance(r.get('sold'),list)]
for start in (cut-width,cut):
    stop=start+width
    buyers=collections.Counter(s['buyer'] for s in sales if start<=s['ts']<stop)
    repeat=sum(n>=2 or any(flag and start-604800<=ts<start for ts,flag,_ in hist.get(name,[])) for name,n in buyers.items())
    expired=[e for e in rows('ledger') if start<=e['ts']<stop and e['kind']=='expire' and e['data'].get('shop')=='lee-sungsoo']
    print(render(start),'sales',sum(buyers.values()),'existing buyers incl same window',repeat,'expired',len(expired),'cost',sum(x['data']['cost'] for x in expired))
    for sku in ['G08f8a849','G0746760c']:
        held=set()
        empty=0
        t=start
        for r in book:
            if r['ts']>stop:break
            if r['ts']>start:
                if not held:empty+=r['ts']-t
                t=r['ts']
            for u in r['bought']:
                if u['sku']==sku:held.add(u['unit'])
            for u in r['sold']+r.get('expired',[]):held.discard(u['unit'])
        # Count supplies by ledger settlement time, including those awaiting a book refresh.
        if not held:
            incoming=[e['ts'] for e in rows('ledger') if t<e['ts']<stop and e['kind']=='supply' and e['data'].get('shop')=='lee-sungsoo' and e['data']['sku']==sku]
            empty+=(min(incoming) if incoming else stop)-t
        print(sku,'stockout min',round(empty/60,1))
