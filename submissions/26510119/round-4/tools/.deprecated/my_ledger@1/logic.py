import httpx, json
def run(args, kit):
 r=httpx.get(kit.market+'/api/ledger',timeout=80); r.raise_for_status(); rows=r.json(); q=args.get('query','').lower(); out=[]
 for row in rows:
  s=json.dumps(row,ensure_ascii=False).lower()
  if (kit.name.lower() in s or kit.address('shop').lower() in s) and (not q or q in s): out.append(row)
 return {'count':len(out),'rows':out[-80:]}
