import httpx

def run(args,kit):
 out={}
 for p in args.get('paths',[]):
  r=httpx.get(kit.market+p,headers={'authorization':'Bearer '+kit.token('shop')} if args.get('auth') else {},timeout=25)
  try: x=r.json()
  except: x=r.text
  if isinstance(x,dict) and 'skills' in x: x={'name':x.get('name'),'skills':x['skills']}
  if p=='/api/catalog' and isinstance(x,list): x={'count':len(x),'sample':x[:5]}
  if isinstance(x,str) and len(x)>18000: x=x[:18000]
  out[p]={'status':r.status_code,'body':x}
 return out