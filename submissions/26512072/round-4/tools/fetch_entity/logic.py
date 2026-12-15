import httpx

def run(args,kit):
    p=args.get('path','/ROUND4.md')
    if not p.startswith('/'): p='/'+p
    r=httpx.get(kit.market+p,timeout=25)
    return {'status':r.status_code,'body':r.text}
