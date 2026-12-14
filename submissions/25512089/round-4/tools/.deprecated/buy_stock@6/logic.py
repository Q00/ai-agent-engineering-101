import time, json, math
from pathlib import Path
import httpx

def integer(x):
    if isinstance(x,bool) or not isinstance(x,(int,str)) or not str(x).isascii() or not str(x).isdigit(): raise ValueError('invalid integer')
    return int(x)

def run(a,kit):
    try:
        quote=a.get('quote_only',True)
        if type(quote) is not bool: raise ValueError('quote_only must be boolean')
        sku=a['sku']; grade=a['grade']; qty=integer(a.get('qty',1)); cap=integer(a['max_cost']); target=integer(a['target_price']); minimum=integer(a.get('min_profit',0))
        if (sku,grade,qty)!=('G08f8a849','B',1) or cap>11714 or target!=13228: raise ValueError('only bounded rice pilot is allowed')
        h={'Authorization':'Bearer '+kit.token('shop')}
        ch=httpx.get(kit.market+'/api/chain',headers=h,timeout=15); ch.raise_for_status(); chain=ch.json()
        bps=integer(chain['market_fee_bps']); network_fee=integer(chain['network_fee_credits'])
        if chain.get('network') not in (None,'maroo-testnet') or bps>=10000: raise ValueError('unexpected chain facts')
        inv=httpx.get(kit.market+'/api/inventory',headers=h,timeout=15); inv.raise_for_status(); units=inv.json().get('units',[])
        if sum(integer(u['cost']) for u in units)>50000: raise ValueError('inventory cost cap exceeded')
        if any(u.get('sku')==sku for u in units): raise ValueError('rice already held')
        if not quote:
            if Path('pilot_attempt.json').exists(): raise ValueError('duplicate attempt; reconcile first')
            if not Path('pilot_approval.json').exists(): raise ValueError('owner approval required')
            with open('pilot_approval.json') as f: ap=json.load(f)
            if ap.get('approved') is not True or ap.get('sku')!=sku or ap.get('grade')!=grade or integer(ap.get('qty'))!=1 or integer(ap.get('max_cost'))!=cap or integer(ap.get('target_price'))!=target or integer(ap.get('expires_at'))<=int(time.time()): raise ValueError('invalid owner approval')
        q=httpx.post(kit.market+'/api/supply',headers=h,json={'sku':sku,'qty':1},timeout=20)
        if q.status_code not in (200,201,402): q.raise_for_status()
        d=q.json(); us=d.get('units') or []; u=us[0] if us and isinstance(us[0],dict) else {}
        cost=integer(d.get('total',d.get('goods',0))); goods=integer(d.get('goods',cost)); storage=integer(d.get('storage',0)); fees=integer(d.get('forum_fees',0))
        raw=u.get('expires_at',d.get('expires_at')); exp=integer(raw) if raw is not None else int(time.time())+integer(d.get('expires_in',0))
        net=target-(target*bps//10000)-network_fee-cost
        if cost>cap or goods!=cost or storage!=0 or fees!=0 or exp-int(time.time())<7*86400 or net<minimum or net*100<cost*10: return {'bought':False,'eligible_estimate':False,'total':cost,'expires_at':exp,'net_estimate':net,'reason':'unsafe or insufficient-profit quote'}
        if quote: return {'bought':False,'eligible_estimate':True,'total':cost,'expires_at':exp,'net_estimate':net}
        Path('pilot_attempt.json').write_text(json.dumps({'sku':sku,'grade':grade,'qty':1,'total':cost,'created_at':int(time.time())}))
        recipient=d.get('recipient') or d.get('to'); wei=integer(d.get('wei',d.get('amount_wei',0)))
        if not recipient or wei<=0: return {'bought':False,'reason':'missing official payment details'}
        tx=kit.pay(recipient,wei,d.get('data','0x'),role='shop')
        if not tx or str(tx)=='0x'+'0'*64: return {'bought':False,'reason':'payment not confirmed'}
        conf=httpx.post(kit.market+'/api/supply/confirm',headers=h,json={'quote_id':d.get('quote_id'),'tx_hash':tx},timeout=20)
        conf.raise_for_status()
        return {'bought':True,'total':cost,'tx_hash':tx,'confirmation':conf.json()}
    except Exception as e: return {'bought':False,'eligible_estimate':False,'reason':str(e)}
