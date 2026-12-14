import httpx,json

def run(args,kit):
 out={}; headers={'Authorization':'Bearer '+kit.token('shop')} if args.get('auth') else {}
 with httpx.Client(timeout=30,follow_redirects=True,headers=headers) as c:
  for p in args.get('paths',[]):
   if not isinstance(p,str) or not p.startswith('/') or p.startswith('//'): continue
   r=c.get(kit.market.rstrip('/')+p)
   try: body=r.json()
   except ValueError: body=r.text
   out[p]={'status':r.status_code,'body':body}
  if 'search' in args:
   r=c.get(kit.market.rstrip('/')+args.get('ledger_path','/api/ledger')); r.raise_for_status(); rows=r.json(); terms=[str(x).lower() for x in args['search']]
   out['search']={'count':len(rows),'first':rows[0].get('seq') if rows else None,'last':rows[-1].get('seq') if rows else None,'matches':[x for x in rows if any(t in json.dumps(x,ensure_ascii=False).lower() for t in terms)]}
  if 'doc_terms' in args:
   r=c.get(kit.market.rstrip('/')+'/ROUND4.md'); r.raise_for_status(); lines=r.text.splitlines(); out['doc']=[line for line in lines if any(t.lower() in line.lower() for t in args['doc_terms'])]
 return out
