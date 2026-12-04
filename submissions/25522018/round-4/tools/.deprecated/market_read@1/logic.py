import httpx
def run(args, kit):
 p=args.get('path','/ROUND4.md')
 if not isinstance(p,str) or not p.startswith('/') or p.startswith('//'): return {'error':'invalid path'}
 r=httpx.get(kit.market.rstrip('/')+p,timeout=20,follow_redirects=False)
 return {'status':r.status_code,'text':r.text}
