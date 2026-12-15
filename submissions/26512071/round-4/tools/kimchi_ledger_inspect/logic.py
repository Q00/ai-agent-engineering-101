import os,json
P='kimchi_checkout_state_v1.json'
def run(args,kit):
 try:
  if not os.path.exists(P):return {'status':'missing'}
  def pairs(p):
   d={}
   for k,v in p:
    if k in d:raise ValueError('duplicate')
    d[k]=v
   return d
  with open(P,encoding='utf8') as f:s=json.load(f,object_pairs_hook=pairs)
  if not isinstance(s,dict) or s.get('schema')!='kimchi-checkout-v1' or not isinstance(s.get('reservations'),dict):return {'status':'invalid'}
  r=s['reservations'];return {'status':'present','reservation_count':len(r),'states':{x:sum(isinstance(v,dict) and v.get('state')==x for v in r.values()) for x in ['RESERVED','SIGNED']}}
 except Exception:return {'status':'invalid'}