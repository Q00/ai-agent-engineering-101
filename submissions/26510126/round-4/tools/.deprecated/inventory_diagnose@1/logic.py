import json,httpx
def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}; out={}
 for u in [kit.shop_url+'/api/inventory',kit.market+'/api/inventory',kit.shop_url+'/api/stock']:
  try:
   r=httpx.get(u,headers=h,timeout=15)
   out[u]={'status':r.status_code,'json':r.json() if r.status_code<300 else r.text}
   if r.status_code<300: break
  except Exception as e: out[u]={'error':str(e)}
 try: out['locks']=json.load(open('checkout_locks.json'))
 except Exception as e: out['locks_error']=str(e)
 open('inventory_diag.json','w').write(json.dumps(out,ensure_ascii=False))
 return out
