from pathlib import Path
import runpy
import time
from pathlib import Path
import httpx

def page(get, after):
    rows=get('/api/ledger?after='+str(after))
    if not isinstance(rows,list) or len(rows)>500:
        raise ValueError('invalid ledger page')
    cursor=max(0,after)
    for row in rows:
        seq,stamp=row.get('seq'),row.get('ts')
        if type(seq) is not int or seq<=cursor or type(stamp) not in (int,float):
            raise ValueError('invalid ledger sequence')
        cursor=seq
    module=sealed()
    return module["merge"](rows,module["read_verified"](Path("state")))

def history(get,since,cursor=None):
    if cursor is None:
        for depth in (500,1000,2000,4000,8000,16000):
            rows=page(get,-depth)
            if not rows or rows[0]['seq']==1 or rows[0]['ts']<=since:
                break
        else:
            raise ValueError('ledger does not cover the requested time')
    else:
        rows=page(get,cursor)
    for _ in range(34):
        if rows: cursor=rows[-1]['seq']
        tail=len(rows)<500
        yield [row for row in rows if row['ts']>=since],cursor,tail
        if tail:return
        rows=page(get,cursor)
    raise ValueError('ledger tail unavailable')

def purchases(rows,shop,start,end):
    result=[]
    for r in rows:
        d=r.get('data') or {}
        if r.get('kind')!='supply' or not start<=r['ts']<end or d.get('shop')!=shop:
            continue
        amounts=[d.get('total'),d.get('storage',0),d.get('fees',0)]
        if any(type(a) is not int or a<0 for a in amounts) or type(d.get('qty')) is not int:
            raise ValueError('invalid supply ledger amount')
        result.append(dict(seq=r['seq'],ts=r['ts'],sku=d['sku'],qty=d['qty'],total=sum(amounts),tx_hash=d.get('tx_hash')))
    return result

def run(args,kit):
    now=time.time(); start=float(args.get('start',now-1200)); end=float(args.get('end',now+1))
    with httpx.Client(base_url=kit.market,timeout=4,follow_redirects=False,trust_env=False) as client:
        def get(path):
            response=client.get(path);response.raise_for_status();return response.json()
        rows=[]
        for batch,_,_ in history(get,start):
            rows.extend(purchases(batch,kit.name,start,end))
    return {'shop_total':sum(row['total'] for row in rows),'purchases':len(rows),'rows':rows[-16:]}


SEALED_TOOL = Path('tools/market_sealed_ledger/logic.py').resolve()


def sealed():
    return runpy.run_path(str(SEALED_TOOL))
