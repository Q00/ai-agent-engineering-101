import httpx,json

def run(args,kit):
 out={}; headers={'Authorization':'Bearer '+kit.token('shop')} if args.get('auth') else {}
 with httpx.Client(timeout=25,follow_redirects=True,headers=headers) as c:
  for p in args.get('paths',[]):
   if not isinstance(p,str) or not p.startswith('/') or p.startswith('//'): continue
   r=c.get(kit.market.rstrip('/')+p)
   try: body=r.json()
   except ValueError: body=r.text
   out[p]={'status':r.status_code,'body':body}
  if 'search' in args:
   terms=[str(x).lower() for x in args['search']]; after=0; count=0; matches=[]; complete=False; last=None
   for i in range(200 if args.get('paginate') else 1):
    r=c.get(kit.market.rstrip('/')+args.get('ledger_path','/api/ledger'),params={'after':after}); r.raise_for_status(); rows=r.json()
    if not rows: complete=True; break
    count+=len(rows); matches.extend(x for x in rows if (not args.get('kinds') or x.get('kind') in args['kinds']) and any(t in json.dumps(x,ensure_ascii=False).lower() for t in terms)); last=rows[-1].get('seq')
    if len(rows)<500: complete=True; break
    if not isinstance(last,int) or last<=after: break
    after=last
   out['search']={'count':count,'last':last,'complete':complete,'matches':matches}
  if 'doc_terms' in args:
   r=c.get(kit.market.rstrip('/')+'/ROUND4.md'); r.raise_for_status(); out['doc']=[line for line in r.text.splitlines() if any(t.lower() in line.lower() for t in args['doc_terms'])]
 return out
