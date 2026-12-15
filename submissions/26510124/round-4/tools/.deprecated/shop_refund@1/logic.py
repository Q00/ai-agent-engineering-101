import json
from pathlib import Path
import httpx

def run(a,k):
 p=Path('state/shop/refunds.json'); p.parent.mkdir(parents=True,exist_ok=True)
 try:d=json.loads(p.read_text())
 except:d={}
 rid=a['request_id']; old=d.get(rid)
 if old and old.get('status')=='refunded': return old
 if old and old.get('status') in ('paying','uncertain_payment'): return {'status':'uncertain_payment','request_id':rid}
 if int(a['amount_credits'])<=0:return {'status':'rejected','reason':'invalid_amount'}
 r=httpx.post(k.market+'/api/refund',json={'order_id':a['order_id'],'recipient':a['recipient'],'amount_credits':a['amount_credits']},timeout=20)
 if r.status_code>=300:return {'status':'rejected','http_status':r.status_code}
 q=r.json(); to=q.get('to',a['recipient']); wei=q.get('wei',a['amount_credits']); data=q.get('data','0x')
 rec={'status':'paying','request_id':rid,'order_id':a['order_id'],'recipient':a['recipient'],'amount_credits':a['amount_credits'],'pay':{'to':to,'wei':wei,'data':data}}
 d[rid]=rec; p.write_text(json.dumps(d))
 try:tx=k.pay(to,wei,data,role='shop')
 except TimeoutError:
  rec['status']='uncertain_payment'; p.write_text(json.dumps(d)); raise
 rec['tx_hash']=tx; rec['status']='refunded'; p.write_text(json.dumps(d)); return rec