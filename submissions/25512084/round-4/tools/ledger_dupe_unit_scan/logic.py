import json,httpx
M='https://market.ourolabs.ai'
OURW='0xfb3e24a4ca5b87e2839c772e075e06a24262f650'
OURHINT=['object-isolated-silent-andrews','fri-mechanical-keyboards-media','rna-busy-alignment-broadway','exercise-feels-instantly-installed','desktop-6busn3f','dariaklt','allan-newcastle-ice-cad']
def s_(o):return json.dumps(o,ensure_ascii=False,sort_keys=True)
def nums(o,acc=None,depth=0):
 if acc is None:acc=[]
 if depth>6:return acc
 if isinstance(o,dict):
  for k,v in o.items():nums(v,acc,depth+1)
 elif isinstance(o,list):
  for v in o:nums(v,acc,depth+1)
 elif isinstance(o,(int,float)) and not isinstance(o,bool):acc.append(o)
 return acc
def ours(d):
 st=s_(d).casefold()
 if OURW in st:return True
 return any(h in st for h in OURHINT)
def run(args,kit):
 target=int(args.get('target',2166));mp=int(args.get('max_pages',600))
 out={'ok':True,'scanned':0,'target_hits':[],'dup_units':[],'dup_orders':[],'errors':[]}
 cur=None;seen=set();units={};orders={};target_hits=[]
 with httpx.Client(timeout=30) as c:
  for _ in range(mp):
   q={} if cur is None else {'after':cur}
   try:r=c.get(M+'/api/ledger',params=q)
   except Exception as e:out['errors'].append('f:'+repr(e)[:100]);break
   if r.status_code!=200:out['errors'].append('st:'+str(r.status_code));break
   try:b=r.json()
   except Exception:out['errors'].append('json');break
   if isinstance(b,dict):b=b.get('entries') or b.get('ledger') or []
   if not b:break
   new=0
   for rec in b:
    seq=rec.get('seq')
    if seq in seen:continue
    seen.add(seq);new+=1;out['scanned']+=1;cur=seq if cur is None else max(cur,seq)
    kind=str(rec.get('kind') or '');d=rec.get('data') or {}
    if kind=='settle':
     u=str(d.get('unit') or '');o=str(d.get('order') or '')
     if u:units.setdefault(u,[]).append({'seq':seq,'ts':rec.get('ts'),'order':o,'buyer':d.get('buyer'),'amount':d.get('amount'),'sku':d.get('sku') or d.get('item'),'shop':(d.get('shop') or '')[:60],'ours':ours(d)})
     if o:orders.setdefault(o,[]).append({'seq':seq,'ts':rec.get('ts'),'unit':u,'buyer':d.get('buyer'),'amount':d.get('amount'),'ours':ours(d)})
    ns=nums(d)
    if any(abs(x-target)<1e-9 for x in ns) and len(target_hits)<40:
     target_hits.append({'seq':seq,'ts':rec.get('ts'),'kind':kind,'buyer':d.get('buyer'),'order':d.get('order'),'unit':d.get('unit'),'sku':d.get('sku') or d.get('item'),'amount':d.get('amount'),'ours':ours(d),'nums':[x for x in ns if abs(x-target)<1e-9][:3],'snippet':s_(d)[:220]})
   if new==0:break
 for u,v in units.items():
  if len(v)>1:
   our=any(x['ours'] for x in v)
   out['dup_units'].append({'unit':u,'n':len(v),'ours':our,'rows':v[:4]})
 for o,v in orders.items():
  if len(v)>1:
   out['dup_orders'].append({'order':o,'n':len(v),'rows':v[:4]})
 out['target_hits']=target_hits
 out['dup_units']=[x for x in out['dup_units'] if x['ours']][:25] or out['dup_units'][:10]
 out['dup_orders']=out['dup_orders'][:15]
 out['counts']={'target_hits':len(target_hits),'dup_units':len(out['dup_units']),'dup_orders':len(out['dup_orders']),'settle_units':len(units)}
 try:open('data/dupe_unit_scan.json','w',encoding='utf8').write(json.dumps(out,ensure_ascii=False))
 except Exception:pass
 return out
