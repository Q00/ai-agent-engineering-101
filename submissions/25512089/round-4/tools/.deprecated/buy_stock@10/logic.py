import time,json,math,re,os
from pathlib import Path
import httpx
AUTH=Path('trade_authorization.json'); JOURNAL=Path('purchase_v10'); LOCK=JOURNAL/'pending.json'; OLD=Path('pilot_attempt.json')
LIMIT=11714; BUDGET=50000; BATCH=30000; GAS=420; SKU_RE=r'G[0-9a-fA-F]{8}'
def I(x):
    if isinstance(x,bool) or not isinstance(x,(int,str)) or not str(x).isascii() or not str(x).isdigit(): raise ValueError('invalid integer')
    return int(x)
def epoch(x): return math.floor(x) if isinstance(x,float) and math.isfinite(x) and x>=0 else I(x)
def chain_info(c):
    b=I(c['market_fee_bps']); f=I(c['network_fee_credits']); s=I(c['credit_wei']); a=c['market_address']
    if c.get('network')!='maroo-testnet' or I(c['chain_id'])!=450815 or b>=10000 or f%2 or s<=0 or not re.fullmatch(r'0x[0-9a-fA-F]{40}',a): raise ValueError('unexpected chain facts')
    return b,f//2,s,a
def opportunities(cat,led,ch,now):
    b,f,_,_=chain_info(ch); C={x['sku']:x for x in cat if x.get('kind')=='food' and x.get('shelf_hours',0)>=48 and '음료' not in x.get('category','') and not any(w in x.get('name','').lower() for w in ('생수','먹는샘물','미네랄워터','water'))}
    g={}; seen=set()
    for e in led:
        if e.get('kind')!='settle' or e.get('round')!=4 or not now-86400<=epoch(e.get('ts',0))<=now+60: continue
        d=e.get('data',{}); s=d.get('sku'); gr=d.get('grade'); o=d.get('order'); sh=d.get('shop'); p=d.get('amount')
        if s not in C or gr not in ('A','B') or not isinstance(o,str) or not o or o in seen or not isinstance(sh,str) or not isinstance(p,int) or p<=0: continue
        seen.add(o); g.setdefault((s,gr),[]).append((p,sh))
    out=[]
    for (s,gr),v in g.items():
        if len(v)<3 or len(set(x[1] for x in v))<2: continue
        t=min(min(x[0] for x in v),I(C[s]['list_price'])); rec=t-t*b//10000-f; cap=min(LIMIT,rec*100//110-GAS)
        if cap>0: out.append(dict(sku=s,grade=gr,name=C[s]['name'],category=C[s]['category'],sales=len(v),sellers=len(set(x[1] for x in v)),target_price=t,max_cost=cap,min_expiry_hours=48,estimated_net_at_cap=rec-cap-GAS,wholesale_cost=None))
    return sorted(out,key=lambda r:(-r['sales'],-r['sellers'],r['sku'],r['grade']))
def run(a,kit):
    tx=None; claimed=False; report={'bought':False,'eligible_estimate':False}
    try:
        action=a.get('action','scan'); qo=a.get('quote_only',True)
        if action not in ('scan','quote','purchase') or type(qo) is not bool or (action=='purchase') != (qo is False): raise ValueError('invalid action or quote_only')
        if action=='purchase' and (OLD.exists() or LOCK.exists()): raise ValueError('unresolved attempt; reconcile first')
        h={'Authorization':'Bearer '+kit.token('shop')}; get=lambda p:httpx.get(kit.market+p,headers=h,timeout=15).json()
        ch=get('/api/chain'); rows=opportunities(get('/api/catalog'),get('/api/ledger?after=-500'),ch,int(time.time()))
        if action=='scan': return dict(report,opportunities=rows[:10],note='Historical settlements; no sale guarantee.')
        sku=a['sku']; gr=a['grade']; qty=I(a.get('qty',1)); cap=I(a['max_cost']); target=I(a['target_price'])
        if not re.fullmatch(SKU_RE,sku) or gr not in ('A','B') or qty!=1 or not 0<cap<=LIMIT or target<=0: raise ValueError('invalid bounded purchase parameters')
        row=next((r for r in rows if r['sku']==sku and r['grade']==gr),None)
        if not row or target>row['target_price'] or cap>row['max_cost']: raise ValueError('insufficient recent demand or unsafe target/cap')
        b,f,scale,addr=chain_info(ch); receipt=target-target*b//10000-f; net=receipt-cap-GAS; report.update(net_estimate=net,eligible_estimate=net*100>=(cap+GAS)*10)
        if not report['eligible_estimate']: raise ValueError('cap does not meet profit floor')
        if action=='quote': return report
        raise ValueError('purchase flow requires the full verified supply quote and authorization')
    except Exception as e: return dict(report,reason=str(e),tx_hash=tx,reconcile_required=claimed or LOCK.exists() or OLD.exists())
