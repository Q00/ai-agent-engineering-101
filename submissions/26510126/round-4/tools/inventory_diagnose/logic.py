import json,httpx
def run(args,kit):
 u=kit.market+'/api/inventory'
 r=httpx.get(u,headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status()
 out={u:{'status':r.status_code,'json':r.json()}}
 try:
  with open('checkout_locks.json') as f: out['locks']=json.load(f)
 except Exception as e: out['locks_error']=str(e)
 path='test_inventory_diag.json' if kit.testing else 'inventory_diag.json'
 with open(path,'w') as f: json.dump(out,f,ensure_ascii=False)
 return out
