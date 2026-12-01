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
 lower=text.lower()
 headers={'Authorization':'Bearer '+kit.token('shop'),'Accept':'application/json'}
 if getattr(kit,'testing',False):
  chain={'round':4,'credit_wei':'1','observed_at':1797000000}
  body={'round':4,'units':[{'unit':'u1','sku':'G3314c8d9','grade':'B','list_price':5700,'expires_at':1797000000,'name':'스파게티','cost':2707},{'unit':'u2','sku':'POT1','grade':'A','list_price':4000,'name':'스테인리스 냄비','cost':2000}]}
 else:
  with httpx.Client(base_url=kit.market,headers=headers,timeout=15) as c:
   cr=c.get('/api/chain'); cr.raise_for_status(); chain=cr.json()
   ir=c.get('/api/inventory'); ir.raise_for_status(); body=ir.json()
 units=body.get('units',[]) if isinstance(body,dict) else []
 if not isinstance(units,list): units=[]
 observed=int((body.get('observed_at') if isinstance(body,dict) else None) or chain.get('observed_at') or time.time())
 inv={'round':body.get('round',chain.get('round',4)) if isinstance(body,dict) else chain.get('round',4),'units':units}
 market=local_direct_market({'inventory':inv,'chain':chain,'observed_at':observed})
 history=args.get('history') if isinstance(args.get('history'),list) else []
 prior=None
 for h in reversed(history):
  if not isinstance(h,dict) or not isinstance(h.get('data'),dict): continue
  d=h['data']
  if d.get('type')=='shop_offer' and h.get('task_id',task)==task:
   prior=d.get('offer_id'); break
 aftercare=any(w in lower for w in ('환불','파손','깨짐','반품','refund','damage','broken'))
 if aftercare:
  return {'reply':'구매·정산 이력이 확인된 파손 또는 환불 문의만 사후지원으로 확인하겠습니다. 원래 주문과 거래 해시를 보내 주세요.','state':'input_required'}
 accept=any(x in text for x in ('수락','구매할게','구매하겠습니다','주문할게','주문하겠습니다','결제할게','결제하겠습니다','살게')) or any(x in lower for x in ('buy','purchase','checkout'))
 if accept:
  if not prior or not task:return {'reply':'이 대화에서 발급한 제안 ID와 작업 정보가 필요합니다.','state':'input_required'}
  return local_direct_accept({'market':market,'inventory':inv,'chain':chain,'observed_at':observed,'now':int(time.time()),'session':session,'shop':kit.name,'shop_url':kit.shop_url,'data':data,'text':text,'prior_offer_id':prior},lambda claims:kit.sign_jwt(claims,role='shop'))
 sku=data.get('sku')
 matching=[]
 for u in units:
  if not isinstance(u,dict): continue
  us=str(u.get('sku') or '')
  name=str(u.get('name') or u.get('title') or '')
  if sku and us==str(sku): matching.append(u)
  elif name and name in text: matching.append(u)
 skus={u.get('sku') for u in matching}
 if not matching or len(skus)!=1 or not text.strip():
  return {'reply':'문의하신 상품명을 정확히 적어 주세요.','state':'input_required'}
 u=matching[0]
 return local_direct_offer({'market':market,'inventory':inv,'chain':chain,'observed_at':observed,'now':int(time.time()),'session':session,'sku':u.get('sku'),'grade':u.get('grade')})
