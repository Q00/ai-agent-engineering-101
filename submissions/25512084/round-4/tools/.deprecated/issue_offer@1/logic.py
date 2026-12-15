import httpx,json,os,time,uuid
def rows(x):
 if isinstance(x,list):return x
 if isinstance(x,dict):
  for k in ('items','units','catalog'):
   if isinstance(x.get(k),list):return x[k]
 return []
def log(x):
 try:
  os.makedirs('logs',exist_ok=True)
  open('logs/offers.jsonl','a',encoding='utf8').write(json.dumps(x,ensure_ascii=False)+'\n')
 except Exception:pass
def run(args,kit):
 sku=str(args.get('sku') or '').strip()
 try:p=int(args.get('price'))
 except Exception:return {'ok':False,'error':'bad_price'}
 task=args.get('task');now=int(time.time())
 net=p-p//100-210
 if net<=0:return {'ok':False,'error':'net_not_positive','net':net}
 try:
  with httpx.Client(timeout=15) as c:
   inv=rows(c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')}).json())
   cat=rows(c.get(kit.market.rstrip('/')+'/api/catalog').json())
 except Exception as e:
  return {'ok':False,'error':'market_unreachable','detail':str(e)[:150]}
 cn={str(x.get('sku','')).lower():x for x in cat if isinstance(x,dict)}
 cand=[u for u in inv if isinstance(u,dict) and str(u.get('sku','')).lower()==sku.lower() and float(u.get('expires_at',0))>now]
 if not cand:return {'ok':False,'error':'no_live_inventory','sku':sku}
 u=min(cand,key=lambda z:float(z.get('expires_at',1e30)))
 name=u.get('name') or cn.get(sku.lower(),{}).get('name') or sku
 pay={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':str(task or uuid.uuid4().hex),'currency':'credits','iat':now,'unit':u.get('unit')}
 if isinstance(u.get('cert'),dict):pay['cert']=u['cert']
 if str(u.get('grade') or '') in ('A','B','C'):pay['claim']=u['grade']
 jwt=kit.sign_jwt(pay,'shop')
 log({'time':now,'task':task,'sku':u['sku'],'price':p,'net':net,'expires_at':u.get('expires_at'),'grade':u.get('grade')})
 return {'ok':True,'checkout_jwt':jwt,'sku':u['sku'],'name':name,'price':p,'net':net,'grade':u.get('grade'),'unit':u.get('unit'),'expires_at':u.get('expires_at')}
