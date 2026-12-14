import json
from pathlib import Path
import httpx

def run(a,k):
 p=Path('state/shop/purchases.json'); p.parent.mkdir(parents=True,exist_ok=True)
 try:d=json.loads(p.read_text())
 except:d={}
 rid=a['request_id']; old=d.get(rid)
 if old and old.get('status')=='confirmed': return old
 if old and old.get('status')=='paying': return {'status':'uncertain_payment','request_id':rid}
 r=httpx.post(k.market+'/api/supply',json={'sku':a['sku'],'qty':a['qty']},timeout=20)
 if r.status_code!=402: return {'status':'rejected','http_status':r.status_code}
 q=r.json(); pay=q['pay']; rec={'status':'paying','request_id':rid,'quote':q.get('quote'),'pay':pay}; d[rid]=rec; p.write_text(json.dumps(d))
 try: tx=k.pay(pay['to'],pay['wei'],pay.get('data','0x'),role='shop')
 except TimeoutError: raise
 rec['tx_hash']=tx; p.write_text(json.dumps(d))
 c=httpx.post(k.market+'/api/supply',json={'quote':q.get('quote'),'tx_hash':tx},timeout=20)
 if c.status_code>=300:return {'status':'uncertain_payment','request_id':rid}
 rec['status']='confirmed'; rec['result']=c.json(); p.write_text(json.dumps(d)); return rec