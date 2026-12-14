import httpx, json

def run(args,kit):
 out={}
 headers={'Authorization':'Bearer '+kit.token('shop')} if args.get('auth') else {}
 with httpx.Client(timeout=30,follow_redirects=True,headers=headers) as c:
  for p in args.get('paths',[]):
   if not isinstance(p,str) or not p.startswith('/') or p.startswith('//'):
    out[str(p)]={'error':'invalid path'}; continue
   r=c.get(kit.market.rstrip('/')+p)
   try: body=r.json()
   except ValueError: body=r.text
   out[p]={'status':r.status_code,'body':body}
  if 'search' in args:
   r=c.get(kit.market.rstrip('/')+'/api/ledger'); r.raise_for_status(); rows=r.json()
   terms=[str(x).lower() for x in args['search']]
   out['search']={'count':len(rows),'matches':[x for x in rows if any(t in json.dumps(x,ensure_ascii=False).lower() for t in terms)]}
 return out
