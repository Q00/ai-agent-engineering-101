import time,json
from pathlib import Path
import httpx

def I(x):
    if isinstance(x,bool) or not isinstance(x,(int,str)) or not str(x).isascii() or not str(x).isdigit(): raise ValueError('invalid integer')
    return int(x)

def run(a,kit):
  try:
    qo=a.get('quote_only',True)
    if type(qo) is not bool: raise ValueError('quote_only must be boolean')
    sku=a['sku']; grade=a['grade']; qty=I(a.get('qty',1)); cap=I(a['max_cost']); target=I(a['target_price']); minimum=I(a.get('min_profit',0))
    if (sku,grade,qty)!=('G08f8a849','B',1) or cap>11714 or target!=13228: raise ValueError('only bounded rice pilot is allowed')
    h={'Authorization':'Bearer '+kit.token('shop')}
    c=httpx.get(kit.market+'/api/chain',headers=h,timeout=15); c.raise_for_status(); chain=c.json()
    bps=I(chain['market_fee_bps']); nf=I(chain['network_fee_credits'])//2
    credit_wei=I(chain.get('credit_wei'))
    market_address=chain.get('market_address')
    if chain.get('network') not in (None,'maroo-testnet') or bps>=10000: raise ValueError('unexpected chain facts')
    if not market_address or credit_wei<=0: raise ValueError('invalid official chain facts')
    inv=httpx.get(kit.market+'/api/inventory',headers=h,timeout=15); inv.raise_for_status(); units=inv.json().get('units',[])
    inventory_cost=sum(I(u['cost']) for u in units)
    if inventory_cost>50000 or any(u.get('sku')==sku for u in units): raise ValueError('inventory constraint')
    if not qo:
      if Path('pilot_attempt.json').exists(): raise ValueError('duplicate attempt; reconcile first')
      p=Path('pilot_approval.json')
      if not p.exists(): raise ValueError('owner approval required')
      ap=json.loads(p.read_text())
      if ap.get('approved') is not True or ap.get('sku')!=sku or ap.get('grade')!=grade or I(ap.get('qty'))!=1 or I(ap.get('max_cost'))!=cap or I(ap.get('target_price'))!=target or I(ap.get('expires_at'))<=int(time.time()): raise ValueError('invalid owner approval')
    q=httpx.post(kit.market+'/api/supply',headers=h,json={'sku':sku,'qty':1},timeout=20)
    if q.status_code not in (200,201,402): q.raise_for_status()
    d=q.json(); quote=d.get('quote'); us=d.get('units') or []; u=us[0] if us and isinstance(us[0],dict) else {}
    if quote is None: raise ValueError('missing quote')
    if len(us)!=1 or u.get('sku')!=sku or u.get('grade')!=grade: raise ValueError('quote unit mismatch')
    cost=I(d.get('total',d.get('goods',0))); goods=I(d.get('goods',cost)); storage=I(d.get('storage',0)); fees=I(d.get('forum_fees',0))
    exp=I(u.get('expires_at',d.get('expires_at',int(time.time())+I(d.get('expires_in',0)))))
    if inventory_cost+cost>50000: raise ValueError('inventory budget exceeded')
    net=target-target*bps//10000-nf-cost
    if cost<=0 or cost>cap or goods!=cost or storage!=0 or fees!=0 or exp-int(time.time())<604800 or net<minimum or net*100<cost*10: return {'bought':False,'eligible_estimate':False,'total':cost,'net_estimate':net,'reason':'unsafe or insufficient-profit quote'}
    if qo: return {'bought':False,'eligible_estimate':True,'total':cost,'expires_at':exp,'net_estimate':net}
    pay=d.get('pay')
    if not isinstance(pay,dict) or not pay.get('to') or I(pay.get('wei',0))<=0: raise ValueError('missing official payment details')
    if str(pay['to']).lower()!=str(market_address).lower(): raise ValueError('invalid payment recipient')
    if I(pay['wei'])!=cost*credit_wei: raise ValueError('invalid payment amount')
    Path('pilot_attempt.json').write_text(json.dumps({'sku':sku,'grade':grade,'qty':1,'total':cost,'created_at':int(time.time())}))
    tx=kit.pay(pay['to'],I(pay['wei']),pay.get('data','0x'),role='shop')
    if not tx or str(tx)=='0x'+'0'*64: raise ValueError('payment not confirmed')
    conf=httpx.post(kit.market+'/api/supply',headers=h,json={'quote':quote,'tx_hash':tx},timeout=20); conf.raise_for_status()
    inv2=httpx.get(kit.market+'/api/inventory',headers=h,timeout=15); inv2.raise_for_status()
    if sum(I(x['cost']) for x in inv2.json().get('units',[]))>50000: raise ValueError('post-purchase inventory cap')
    return {'bought':True,'total':cost,'tx_hash':tx,'confirmation':conf.json()}
  except Exception as e: return {'bought':False,'eligible_estimate':False,'reason':str(e)}
