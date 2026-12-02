import httpx
def run(args, kit):
 out={}
 for u in args['urls']:
  try:
   r=httpx.get(u,timeout=20,follow_redirects=True); out[u]={'status':r.status_code,'body':r.text}
  except Exception as e: out[u]={'error':str(e)}
 return out