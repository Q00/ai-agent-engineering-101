import httpx,json
def run(args,kit):
 p=args.get('path','/ROUND4.md')
 if not isinstance(p,str) or not p.startswith('/') or p.startswith('//'): return {'error':'invalid path'}
 try:
  r=httpx.get(kit.market.rstrip('/')+p,timeout=20,follow_redirects=False)
  return {'status':r.status_code,'text_ascii':json.dumps(r.text,ensure_ascii=True)}
 except httpx.HTTPError as e:
  return {'error':str(e).encode('ascii','backslashreplace').decode('ascii')}
