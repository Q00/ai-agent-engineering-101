import httpx

def run(args,kit):
 r=httpx.get(kit.market+'/api/catalog',timeout=15); r.raise_for_status(); rows=r.json()
 q=args.get('query','').lower(); cat=args.get('category','').lower()
 rows=[x for x in rows if q in x.get('name','').lower() and cat in x.get('category','').lower()]
 return rows[:min(int(args.get('limit',100)),200)]
