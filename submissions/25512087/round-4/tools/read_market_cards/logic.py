import httpx

def run(args,kit):
 paths=args.get('paths') or ['/ROUND4.md']; out={}; q=args.get('query','').lower()
 with httpx.Client(timeout=20) as c:
  for p in paths:
   try:
    r=c.get(kit.market.rstrip('/')+p); text=r.text
    if q:
     lines=text.splitlines(); hits=[i for i,l in enumerate(lines) if q in l.lower()]; text='\n'.join('\n'.join(lines[max(0,i-2):i+4]) for i in hits[:20])
    out[p]={'status':r.status_code,'body':text[:20000]}
   except Exception as e: out[p]={'error':str(e)}
 return out
