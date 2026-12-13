import time,json,math,httpx
from pathlib import Path

def integer(x):
 if isinstance(x,bool) or not isinstance(x,(int,str)) or not str(x).isascii() or not str(x).isdigit():raise ValueError('invalid integer')
 return int(x)
def dt(x):
 if isinstance(x,float) and math.isfinite(x) and x>=0:return math.floor(x)
 return integer(x)
def run(a,kit):
 quote=a.get('quote_only',True)
 try:
  if type(quote) is not bool:raise ValueError('quote_only must be boolean')
  sku=a['sku'];grade=a['grade'];qty=integer(a.get('qty',1));cap=integer(a['max_cost']);target=integer(a['target_price'])
  if (sku,grade,qty)!=('G08f8a849','B',1) or cap>11714 or target!=13228:raise ValueError('only bounded rice pilot is allowed')
  h={'Authorization':'Bearer '+kit.token('shop')};c=httpx.get(kit.market+'/api/chain',headers=h,timeout=15);c.raise_for_status();ch=c.json();bps=integer(ch['market_fee_bps']);nf=integer(ch['network_fee_credits'])
  if ch.get('network') not in (None,'maroo-testnet') or bps>=10000 or nf%2:raise ValueError('unexpected chain or fees')
  r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=15);r.raise_for_status();inv=r.json();units=inv.get('units',[])
  total=sum(integer(u['cost']) for u in units)
  if total>50000:raise ValueError('inventory cost cap exceeded')
  if any(u.get('sku')==sku for u in units):raise ValueError('rice already held')
  if not quote:
   if Path('pilot_attempt.json').exists():raise ValueError('pilot already attempted; reconcile first')
   if not Path('pilot_approval.json').exists():raise ValueError('owner approval required')
   ap=json.load(open('pilot_approval.json'))
   if ap.get('approved') is not True or ap.get('sku')!=sku or ap.get('grade')!=grade or ap.get('qty')!=1 or integer(ap.get('max_cost'))!=cap or integer(ap.get('target_price'))!=target or integer(ap.get('expires_at'))<=int(time.time()):raise ValueError('invalid owner approval')
  with httpx.Client(base_url=kit.market,timeout=20) as cl:
   q=cl.post('/api/supply',headers=h,json={'sku':sku,'qty':1});q.raise_for_status();data=q.json()
  cost=integer(data.get('total',data.get('goods',0)))
  exp=integer(data.get('expires_at',int(time.time())+dt(data.get('expires_in',0))))
  if cost>cap or exp-int(time.time())<7*86400 or integer(data.get('goods',cost))!=cost or integer(data.get('storage',0))!=0 or integer(data.get('forum_fees',0))!=0:return {'bought':False,'eligible_estimate':False,'reason':'unsafe quote'}
  if not quote:return {'bought':False,'eligible_estimate':False,'reason':'approval present; purchase disabled pending final review'}
  return {'bought':False,'eligible_estimate':True,'total':cost,'expires_at':exp,'net_estimate':target-target*bps//10000-nf//2-cost}
 except Exception as e:return {'bought':False,'eligible_estimate':False,'reason':str(e)}
