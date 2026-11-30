import httpx
def run(args,kit):
 r=httpx.get(kit.market+'/api/board',timeout=10); r.raise_for_status(); d=r.json(); s=d.get('shops',[]); return {'round':d.get('round'),'shop_count':len(s),'ours':[{'name':x.get('name'),'rank':x.get('rank')} for x in s if x.get('name')==kit.name]}
