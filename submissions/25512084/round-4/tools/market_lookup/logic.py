import httpx
def run(args,kit):
 out={}
 with httpx.Client(timeout=30) as c:
  for it in args.get('items') or ['shops']:
   if it not in ('shops','agents'): continue
   r=c.get(f'{kit.market}/api/{it}'); r.raise_for_status(); j=r.json(); rows=j.get(it,j.get('items',j.get('data',[]))) if isinstance(j,dict) else []
   rows=[x for x in rows if isinstance(x,dict)]; selected=rows
   if args.get('buyer_cards'): selected=[x for x in selected if 'buyer' in (x.get('roles') or []) and x.get('card')]
   terms=[str(args.get(k) or '').lower() for k in ('name','url','pubkey')]; terms=[x for x in terms if x]
   if terms: selected=[x for x in selected if any(t in str(x).lower() for t in terms)]
   out[it]={'count':len(rows),'matched':len(selected),'found':selected[:100] if args.get('buyer_cards') else selected[:10]}
   if args.get('list'): out[it]['rows']=[{'name':x.get('name'),'url':x.get('url'),'pubkey':x.get('pubkey'),'roles':x.get('roles')} for x in selected]
 return out