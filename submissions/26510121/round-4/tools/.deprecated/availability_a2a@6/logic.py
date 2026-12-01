import sys,time
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path.cwd()))

def run(args,kit):
 import httpx
 from shop.negotiation_bridge import local_direct_market,local_direct_offer,local_direct_accept
 text=str(args.get('text') or '')
 data=args.get('data') if isinstance(args.get('data'),dict) else {}
 task=str(args.get('task_id') or '')
 session=task
 headers={'Authorization':'Bearer '+kit.token('shop'),'Accept':'application/json'}
 if getattr(kit,'testing',False):
  chain={'round':4,'credit_wei':'1','observed_at':1797000000}
  body={'round':4,'units':[{'unit':'u1','sku':'G3314c8d9','grade':'B','list_price':5700,'expires_at':1797000000,'name':'상품','cost':2707}]}
 else:
  with httpx.Client(base_url=kit.market,headers=headers,timeout=15) as c:
   cr=c.get('/api/chain'); cr.raise_for_status(); chain=cr.json()
   ir=c.get('/api/inventory'); ir.raise_for_status(); body=ir.json()
 units=body.get('units',[]) if isinstance(body,dict) else []
 if not isinstance(units,list): units=[]
 observed=int(body.get('observed_at') or chain.get('observed_at') or time.time()) if isinstance(body,dict) else int(time.time())
 inv={'round':body.get('round',chain.get('round',4)) if isinstance(body,dict) else chain.get('round',4),'units':units}
 market=local_direct_market({'inventory':inv,'chain':chain,'observed_at':observed})
 history=args.get('history') if isinstance(args.get('history'),list) else []
 prior=None
 for h in reversed(history):
  if isinstance(h,dict) and h.get('data',{}).get('type')=='shop_offer':
   prior=h.get('data',{}).get('offer_id'); break
 accept=any(x in text for x in ('수락','구매할게','구매하겠습니다','주문할게','주문하겠습니다','결제할게','결제하겠습니다','살게')) or any(x in text.lower() for x in ('buy','purchase','checkout'))
 sku=data.get('sku')
 matching=[u for u in units if isinstance(u,dict) and (not sku or u.get('sku')==sku)]
 if accept:
  if not prior or not task:return {'reply':'이 대화에서 발급한 제안 ID와 작업 정보가 필요합니다.','state':'input_required'}
  return local_direct_accept({'market':market,'inventory':inv,'chain':chain,'observed_at':observed,'now':int(time.time()),'session':session,'shop':kit.name,'shop_url':kit.shop_url,'data':data,'text':text,'prior_offer_id':prior},lambda claims:kit.sign_jwt(claims,role='shop'))
 if not matching or len({u.get('sku') for u in matching})!=1 or not text.strip():
  return {'reply':'문의하신 상품의 규격이나 수량을 확인해 주세요.','state':'input_required'}
 return local_direct_offer({'market':market,'inventory':inv,'chain':chain,'observed_at':observed,'now':int(time.time()),'session':session,'sku':matching[0].get('sku'),'grade':matching[0].get('grade')})
