import json,os,time
from pathlib import Path

def load(p,d):
 try:return json.loads(Path(p).read_text())
 except:return d

def save(p,x):
 q=Path(p);q.parent.mkdir(parents=True,exist_ok=True);t=Path(str(q)+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,separators=(',',':')));t.replace(q)

def run(args,kit):
 uid=str(args.get('unit_id') or ''); oid=str(args.get('order_id') or ''); sku=str(args.get('sku') or '')
 try: price=int(args.get('price'))
 except:return {'status':'rejected','reason':'invalid price'}
 if not uid or not oid or price<=0:return {'status':'rejected','reason':'required fields'}
 rp='state/shop/reservations.json'; ep='state/shop/checkout_events.json'; rs=load(rp,{})
 old=rs.get(uid)
 if old and old.get('state') in ('reserved','sold'):
  if old.get('state')=='reserved' and old.get('order_id')==oid:return {'status':'ok','reused':True,'checkout_jwt':old['checkout_jwt'],'unit_id':uid,'order_id':oid,'price':old['price']}
  return {'status':'rejected','reason':'unit already reserved','unit_id':uid}
 try:
  r=__import__('httpx').get(kit.market+'/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')},timeout=20);r.raise_for_status();data=r.json()
 except Exception as e:return {'status':'rejected','reason':'inventory unavailable'}
 unit=next((u for u in data.get('units',[]) if str(u.get('unit'))==uid),None)
 if not unit or unit.get('available',True) is False:return {'status':'rejected','reason':'unit not available'}
 if sku and str(unit.get('sku'))!=sku:return {'status':'rejected','reason':'sku mismatch'}
 sku=str(unit.get('sku')); grade=unit.get('grade'); claim=args.get('claim') or grade
 if claim not in ('A','B','C'):return {'status':'rejected','reason':'invalid claim'}
 if grade in ('A','B','C') and ('ABC'.index(claim)<'ABC'.index(grade)):return {'status':'rejected','reason':'claim exceeds grade'}
 try: wh=int(args.get('warranty_hours') or 0)
 except:return {'status':'rejected','reason':'invalid warranty'}
 if not 0<=wh<=72:return {'status':'rejected','reason':'invalid warranty'}
 now=int(time.time()); payload={'id':'co-'+oid+'-'+uid,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':oid,'currency':'credits','iat':now,'unit':uid,'claim':claim,'warranty_hours':wh}
 rs[uid]={'state':'reserving','order_id':oid,'price':price,'at':now};save(rp,rs)
 jwt=kit.sign_jwt(payload,'shop');rs[uid].update({'state':'reserved','checkout_jwt':jwt,'sku':sku,'grade':grade,'claim':claim,'warranty_hours':wh});save(rp,rs)
 ev=load(ep,[]);ev.append({'event':'checkout_issued','order_id':oid,'unit_id':uid,'sku':sku,'price':price,'at':now});save(ep,ev)
 return {'status':'ok','reused':False,'checkout_jwt':jwt,'unit_id':uid,'order_id':oid,'sku':sku,'price':price,'grade':grade,'claim':claim,'warranty_hours':wh}