import json
from pathlib import Path
import httpx

def run(a,k):
 p=Path('state/shop/purchases.json'); p.parent.mkdir(parents=True,exist_ok=True)
 try:d=json.loads(p.read_text())
 except Exception:d={}
 rid=a.get('request_id'); old=d.get(rid)
 if not rid or not a.get('sku') or int(a.get('qty',0))<=0:return {'status':'rejected','reason':'invalid_args'}
 if old:
  if old.get('status')=='confirmed':return old
  if old.get('status') in ('paying','uncertain_payment'):return {'status':'uncertain_payment','request_id':rid}
 h={'Authorization':'Bearer '+k.token('shop')}
 r=httpx.post(k.market+'/api/supply',headers=h,json={'sku':a['sku'],'qty':a['qty']},timeout=20)
 if r.status_code!=402:return {'status':'rejected','http_status':r.status_code}
 q=r.json(); pay=q.get('pay',{}); total=q.get('total')
 if not isinstance(pay,dict) or not pay.get('to') or pay.get('wei') is None or not q.get('quote') or not isinstance(total,(int,float)):
  return {'status':'rejected','reason':'invalid_quote'}
 pol=a.get('_shop_policy') or {}; cap=pol.get('max_new_stock_cost_credits')
 if isinstance(cap,(int,float)) and total>cap:return {'status':'rejected','reason':'budget'}
 rec={'status':'paying','request_id':rid,'sku':a['sku'],'qty':a['qty'],'quote':q.get('quote'),'total':total,'pay':pay}
 d[rid]=rec; p.write_text(json.dumps(d,ensure_ascii=False))
 try:tx=k.pay(pay['to'],pay['wei'],pay.get('data','0x'),role='shop')
 except TimeoutError:
  rec['status']='uncertain_payment'; p.write_text(json.dumps(d,ensure_ascii=False)); raise
 rec['tx_hash']=tx; p.write_text(json.dumps(d,ensure_ascii=False))
 c=httpx.post(k.market+'/api/supply',headers=h,json={'quote':q['quote'],'tx_hash':tx},timeout=20)
 if c.status_code>=300:
  rec['status']='uncertain_payment'; p.write_text(json.dumps(d,ensure_ascii=False)); return {'status':'uncertain_payment','request_id':rid}
 rec['status']='confirmed'; rec['result']=c.json(); p.write_text(json.dumps(d,ensure_ascii=False)); return rec
