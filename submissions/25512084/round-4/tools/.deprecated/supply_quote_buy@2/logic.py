import httpx,time

def run(args,kit):
 q=args.get('quote_data') or {}; units=q.get('units') or []; sku=args.get('sku'); grade=args.get('grade'); sale=int(args.get('sale_price',0)); profit=int(args.get('min_profit',500)); hours=float(args.get('min_shelf_hours',24))
 if len(units)!=1 or not sku or grade not in ('A','B','C') or sale<=0 or profit<0 or hours<0:return {'ok':False,'reason':'invalid'}
 u=units[0];total=int(q.get('total',0));pay=q.get('pay') or {};expiry=u.get('expires_at');supplied=float(u.get('supplied_at') or 0);now=time.time()
 if u.get('sku')!=sku or u.get('grade')!=grade or total<=0 or total>sale-sale//100-210-profit or (expiry is not None and float(expiry)-now<hours*3600) or not 0<=now-supplied<=100 or not q.get('quote') or not all(k in pay for k in ('to','wei','data')) or int(pay.get('wei',0))!=total*10**15:return {'ok':False,'reason':'guard_failed','total':total,'unit':u}
 tx=kit.pay(pay['to'],str(pay['wei']),pay['data'],role='shop');h=tx[0] if isinstance(tx,(tuple,list)) else tx
 r=httpx.post(kit.market.rstrip('/')+'/api/supply',headers={'authorization':'Bearer '+kit.token('shop')},json={'quote':q['quote'],'tx_hash':h},timeout=10)
 try:body=r.json()
 except Exception:body=r.text[:500]
 return {'ok':r.status_code<400,'status':r.status_code,'tx_hash':h,'body':body,'unit':u,'total':total}
