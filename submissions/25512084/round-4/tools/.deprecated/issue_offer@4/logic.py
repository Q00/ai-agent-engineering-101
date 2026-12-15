import httpx,time,uuid,json,os
def run(args,kit):
 sku=str(args.get('sku','')); grade=str(args.get('grade','')).upper(); task=str(args.get('task',''))
 try:p=int(args.get('price',0))
 except:return {'ok':False,'error':'bad_price'}
 if grade not in ('A','B','C') or not task:return {'ok':False,'error':'grade_and_task_required'}
 if p-p//100-210<=0:return {'ok':False,'error':'net_not_positive'}
 rows=[]
 with httpx.Client(timeout=15) as c:
  for page in range(100):
   r=c.get(kit.market.rstrip('/')+'/api/inventory',params={'page':page,'page_size':10},headers={'authorization':'Bearer '+kit.token('shop')});r.raise_for_status(); data=r.json()
   if isinstance(data,dict):data=data.get('body',data)
   batch=data if isinstance(data,list) else data.get('items',[])
   rows.extend(batch)
   if len(batch)<10:break
  else:return {'ok':False,'error':'inventory_pagination_limit'}
 now=int(time.time()); candidates=[u for u in rows if str(u.get('sku','')).lower()==sku.lower() and u.get('grade')==grade and float(u.get('expires_at',0))>now]
 if not candidates:return {'ok':False,'error':'no_matching_inventory'}
 u=min(candidates,key=lambda x:float(x['expires_at']))
 pay={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':task,'currency':'credits','iat':now,'unit':u['unit'],'claim':grade}
 if isinstance(u.get('cert'),dict):pay['cert']=u['cert']
 token=kit.sign_jwt(pay,'shop')
 if not getattr(kit,'testing',False):
  os.makedirs('logs',exist_ok=True)
  with open('logs/offers.jsonl','a',encoding='utf8') as f:f.write(json.dumps({'time':now,'task':task,'sku':sku,'grade':grade,'price':p,'unit':u['unit']},ensure_ascii=False)+'\n')
 return {'ok':True,'checkout_jwt':token,'sku':sku,'grade':grade,'unit':u['unit'],'price':p,'expires_at':u['expires_at']}
