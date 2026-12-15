import json
from pathlib import Path
import httpx

def run(a,k):
 p=Path('state/shop/refunds.json'); p.parent.mkdir(parents=True,exist_ok=True)
 try:d=json.loads(p.read_text())
 except Exception:d={}
 rid=a.get('request_id'); old=d.get(rid)
 if not rid or not a.get('order_id') or not a.get('recipient') or int(a.get('amount_credits',0))<=0:return {'status':'rejected','reason':'invalid_args'}
 if old and old.get('status')=='refunded':return old
 if old and old.get('status') in ('paying','uncertain_payment'):return {'status':'uncertain_payment','request_id':rid}
 r=httpx.get(k.market+'/api/chain',timeout=20); r.raise_for_status(); ch=r.json(); cw=ch.get('credit_wei')
 if not isinstance(cw,int) or cw<=0:return {'status':'rejected','reason':'invalid_credit_wei'}
 credits=int(a['amount_credits']); wei=credits*cw
 rec={'status':'paying','request_id':rid,'order_id':a['order_id'],'recipient':a['recipient'],'amount_credits':credits,'credit_wei':cw,'pay':{'to':a['recipient'],'wei':wei,'data':'0x'}}
 d[rid]=rec; p.write_text(json.dumps(d,ensure_ascii=False))
 try:tx=k.pay(a['recipient'],wei,'0x',role='shop')
 except TimeoutError:
  rec['status']='uncertain_payment'; p.write_text(json.dumps(d,ensure_ascii=False)); raise
 rec['tx_hash']=tx; rec['status']='refunded'; p.write_text(json.dumps(d,ensure_ascii=False)); return rec
