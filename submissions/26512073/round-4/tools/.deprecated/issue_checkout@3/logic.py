import json,time,hashlib

def run(args,kit):
 u=args.get('unit',{}); p=int(args.get('price',0)); x=int(args.get('extra_cost',0)); near=bool(args.get('near_expiry_verified',False)); now=int(u.get('now',time.time())); c=int(u.get('cost',u.get('purchase_cost',0)))+x
 if p<=0:return {'error':'invalid_price'}
 if u.get('perishable',u.get('category') in ('food','식품')):
  e=u.get('expiry')
  if e is None or int(e)<=now:return {'error':'expired_or_missing_expiry'}
  if int(e)-now<float(args.get('min_hours',0))*3600:return {'error':'insufficient_shelf_life'}
 fee=p//100; net=p-fee-210; total=c+210
 if near:
  if net*2<total:return {'error':'loss_exceeds_50_percent'}
 elif net<=total:return {'error':'not_profitable_after_costs'}
 payload={'unit':u,'price':p,'extra_cost':x,'fee':fee,'network':210,'total_cost':total,'net':net,'issued_at':now}; ref=hashlib.sha256(kit.canon(payload)).hexdigest()[:32]; payload['checkout_ref']=ref
 try:
  with open('holds.json','w',encoding='utf-8') as f: json.dump({'ref':ref,'status':'issued','payload':payload},f,ensure_ascii=False)
 except Exception: pass
 return {'checkout_ref':ref,'status':'issued','price':p,'total_cost':total,'net':net}
