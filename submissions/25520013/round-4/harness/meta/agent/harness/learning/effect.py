"""Equal windows on each side of a restart. Compare counts, not inferred causal effects."""
import collections,json,statistics,re,sys,time
from pathlib import Path
import runner
sys.path.insert(0,str(runner.M))
import measure as m
C=runner.C
A=runner.A
M=runner.M
def data(f):
    return list(m.rows(f))
def read(f): return json.loads(f.read_bytes())
def report(t,width=10800):
    mem=read(C/'memory.json')
    sells=mem['settled']
    buys=mem['supplies']
    states=data(M.parent/'state.jsonl')
    books=[a for a in data(A/'data/book.jsonl') if 'balance' in a and 'ts' in a]
    history=read(A/'data/customer_book.json')['hist']
    # The deployment fell between book checks. The ledger confirms no intervening trade.
    if t==1797067877:
        opening=min((r for r in books if r['ts']>=t),key=lambda r:r['ts'])
        books.append(dict(opening,ts=t))
        final=read(runner.HERE/'evidence/end-stock.json')
        books.append(dict(ts=final['source_ts'],balance=final['balance'],inventory_cost=final['cost'],units=final['units']))
    views=data(A/'logs/react.jsonl')
    times=data(C/'timing.jsonl')
    analyses=data(C/'analyses.jsonl')
    errors=data(C/'errors.jsonl')
    def snapshot(at):
        s=max((s for s in states if s.get('ts',0)<=at and s.get('rank')),key=lambda s:s['ts'])
        b=max((b for b in books if b['ts']<=at),key=lambda b:b['ts'])
        return dict(cash=b['balance'],inventory=b.get('inventory_cost'),units=b.get('units'),rank=s['rank'],rank_age=round(at-s['ts']),book_age=round(at-b['ts']))
    def section(start,end):
        def inside(r):return start<=r.get('ts',0)<end
        sales=[s for s in sells if inside(s)]
        counts=collections.Counter(s['buyer'] for s in sales if s.get('buyer'))
        past={s['buyer'] for s in sells if start-7*m.DAY<=s['ts']<start}
        repeat=sum(n>1 or k in past or any(ours and start-7*m.DAY<=ts<start for ts,ours,_ in history.get(k,[])) for k,n in counts.items())
        decision=[r for r in views if inside(r)]
        speed=[x['ms'] for x in times if inside(x)]
        calls=[a for a in analyses if inside(a)]
        visible={}
        looked=0
        for r in decision:
            if r.get('action')!='look': continue
            try: screen=json.loads(r['observation'])['result']
            except (ValueError,TypeError,KeyError):continue
            if '보정 하/중' in screen or '유사 ' in screen: looked+=1
            for label,sku in re.findall(r'(잔량 위험|결품 수요|게시 재고차|미응 재고) (G[0-9a-f]{8})',screen):
                prev=[a for a in analyses if a['ts']<=r['ts']<a['expires']]
                if not prev:continue
                advice=prev[-1]
                role={'잔량 위험':'price','결품 수요':'buy','게시 재고차':'forum','미응 재고':'customers'}[label]
                visible.setdefault((advice['window'],role,sku),(r['ts'],advice['expires']))
        matches=0
        for (_,role,sku),(seen,expiry) in visible.items():
            for r in decision:
                if not seen<r['ts']<expiry or r.get('action')!=role:continue
                args=r.get('args') or {}
                if sku not in str(args): continue
                if role=='price' and not args.get('credits'):continue
                if role=='buy' and args.get('mode')=='preview':continue
                if 'FAIL:' in str(r.get('observation')) or '"ok": false' in str(r.get('observation')): continue
                matches+=1
                break
        real=[r for r in errors if inside(r) and r['horizon']==1200 and r['ts']+1200<=end]
        ae=[abs(v) for r in real for v in r['error'].values()]
        return dict(start=snapshot(start),end=snapshot(end),buys=sum(n for t,n in buys if start<=t<end),sales=len(sales),
          gross=sum(r['amount'] for r in sales),buyers=len(counts),repeat=repeat,twice=sum(n>=2 for n in counts.values()),
          look=looked,analyses=len(calls),small=sum(r['small_calls'] for r in calls),large=sum(r['large_calls'] for r in calls),
          latency_ms=[round(statistics.median([r['pipeline_ms'] for r in calls]),1),max(r['pipeline_ms'] for r in calls)] if calls else None,
          refresh=len(speed),refresh_median=statistics.median(speed) if speed else None,adoption=[matches,len(visible)],
          mae20=round(statistics.mean(ae),4) if ae else None,forecast_windows=len(real),n=len(ae))
    print('cut',t,'settlement watermark',mem['ledger_at'],'through',t+width)
    for start in (t-width,t):print(json.dumps(section(start,start+width)))
if __name__=='__main__':
    report(*map(int,sys.argv[1:]))
