import httpx

def pick(entries,name):
 out=[]
 for e in entries if isinstance(entries,list) else []:
  d=e.get('data') if isinstance(e,dict) else None
  if isinstance(d,dict) and d.get('shop')==name:
   out.append({'seq':e.get('seq'),'ts':e.get('ts'),'kind':e.get('kind'),'data':d})
 return out

def run(args,kit):
 n=max(1,min(500,int(args.get('last',200))))
 r=httpx.get(kit.market.rstrip('/')+'/api/ledger',params={'after':-n},timeout=15)
 if r.status_code!=200:return {'ok':False,'status':r.status_code}
 mine=pick(r.json(),kit.name)
 return {'ok':True,'count':len(mine),'entries':mine[-50:]}
