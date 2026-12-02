import httpx
def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}
 out={}
 for p in args['paths']:
  r=httpx.get(kit.market+p,headers=h,timeout=25)
  try: out[p]={'status':r.status_code,'data':r.json()}
  except: out[p]={'status':r.status_code,'data':r.text}
 return out