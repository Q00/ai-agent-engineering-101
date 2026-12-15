import json,os

def run(args,kit):
 p='data/customer_history.json'
 if not os.path.exists(p): return {'status':'not_found'}
 with open(p,encoding='utf8') as f:x=json.load(f)
 before=len(x.get('settlements',[])); removed=[]
 kept=[]
 for r in x.get('settlements',[]):
  if str(r.get('buyer_id'))=='b' and str(r.get('seq')) in ('1','2'):
   removed.append(r.get('seq'))
  else: kept.append(r)
 x['settlements']=kept
 x['buyers']={}
 for r in kept:
  b=str(r.get('buyer_id'));z=x['buyers'].setdefault(b,{'purchase_count':0,'sku_counts':{},'grade_counts':{},'prices':{},'last_purchase_timestamp':None});z['purchase_count']+=1;s=r.get('sku','unknown');g=r.get('grade','unknown');z['sku_counts'][s]=z['sku_counts'].get(s,0)+1;z['grade_counts'][g]=z['grade_counts'].get(g,0)+1;z['prices'].setdefault(s,[]).append({'amount':r.get('amount'),'seq':r.get('seq'),'timestamp':r.get('timestamp')});t=r.get('timestamp')
  if t is not None and (z['last_purchase_timestamp'] is None or str(t)>str(z['last_purchase_timestamp'])):z['last_purchase_timestamp']=t
 with open(p,'w',encoding='utf8') as f:json.dump(x,f,ensure_ascii=False)
 return {'removed_seqs':removed,'before':before,'after':len(kept),'buyer_count':len(x['buyers'])}
