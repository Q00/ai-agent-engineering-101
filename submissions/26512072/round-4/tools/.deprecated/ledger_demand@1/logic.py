import httpx, collections

def run(args, kit):
 r=httpx.get(kit.market+'/api/ledger',timeout=25); r.raise_for_status(); x=r.json()
 if isinstance(x,list): rows=x
 elif isinstance(x,dict):
  rows=next((v for v in x.values() if isinstance(v,list)),[])
 else: rows=[]
 settlements=[a for a in rows if isinstance(a,dict) and ('settle' in str(a.get('type',a.get('event',a.get('kind','')))).lower())]
 c=collections.Counter(); examples={}
 for a in settlements:
  d=a.get('data',a.get('payload',{})); d=d if isinstance(d,dict) else {}; sku=a.get('sku') or d.get('sku'); name=a.get('name') or d.get('name');
  if sku: c[(sku,name or '')]+=1; examples[sku]=a
 return {'status':r.status_code,'shape':list(x.keys()) if isinstance(x,dict) else type(x).__name__,'rows':len(rows),'settlements':len(settlements),'top':[{'sku':s,'name':n,'count':v} for (s,n),v in c.most_common(40)],'sample':rows[-2:] if rows else x}
