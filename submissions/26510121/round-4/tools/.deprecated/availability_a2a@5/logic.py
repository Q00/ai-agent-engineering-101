import sys,time
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path.cwd()))

def run(args,kit):
 import httpx
 from shop.negotiation_bridge import local_direct_offer,local_direct_accept
 text=str(args.get('text') or ''); data=args.get('data') if isinstance(args.get('data'),dict) else {}
 task=str(args.get('task_id') or ''); session=str(data.get('session') or args.get('context_id') or task)
 headers={'Authorization':'Bearer '+kit.token('shop'),'Accept':'application/json'}
 if getattr(kit,'testing',False): body={'round':4,'units':[{'unit':'u1','sku':'G3314c8d9','grade':'B','list_price':5700,'expires_at':1797000000,'name':'상품'}]}
 else:
  with httpx.Client(base_url=kit.market,headers=headers,timeout=15) as c:
   r=c.get('/api/inventory'); r.raise_for_status(); body=r.json()
 units=[u for u in (body.get('units',[]) if isinstance(body,dict) else []) if isinstance(u,dict)]; sku=data.get('sku')
 chosen=next((u for u in units if not sku or u.get('sku')==sku),None); now=int(time.time())
 if not chosen:return {'reply':'현재 확인된 재고가 없습니다.','state':'completed'}
 inv={'round':body.get('round',4),'units':[chosen]}; observed=int(body.get('observed_at') or now)
 accept=any(x in text for x in ('수락','구매할게','구매하겠습니다','주문할게','주문하겠습니다','결제할게','결제하겠습니다','살게')) or any(x in text.lower() for x in ('buy','purchase','checkout'))
 if accept:
  prior=data.get('offer_id') or data.get('offerId')
  if not prior or not task or session!=task or str(data.get('task_id') or task)!=task:return {'reply':'이 대화에서 발급한 제안 ID와 작업 정보가 필요합니다.','state':'input_required'}
  claims={'task':task,'session':session,'offer_id':prior,'shop':kit.address('shop'),'iat':now,'sku':chosen.get('sku'),'unit':chosen.get('unit'),'price':chosen.get('list_price'),'currency':'credits'}
  return local_direct_accept({'market':kit.market,'inventory':inv,'observed_at':observed,'now':now,'session':session,'shop':kit.name,'shop_url':kit.shop_url,'data':data,'text':text,'prior_offer_id':prior},lambda c:{'checkout_jwt':kit.sign_jwt(c,role='shop'),'claims':c})
 return local_direct_offer({'market':kit.market,'inventory':inv,'observed_at':observed,'now':now,'session':session,'sku':chosen.get('sku'),'grade':chosen.get('grade')})
