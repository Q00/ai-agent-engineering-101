import time, httpx

def run(args, kit):
    r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    if r.status_code!=200: return {'ok':False,'error':'inventory unavailable'}
    u=next((x for x in r.json().get('units',[]) if x.get('unit')==args.get('unit') and x.get('sku')==args.get('sku')),None)
    if not u: return {'ok':False,'error':'unit unavailable'}
    now=int(time.time()); price=int(args.get('price',0)); exp=float(u.get('expires_at') or 0); cost=int(u['cost']); grade=str(u.get('grade',''))
    if price<=0 or exp<=now: return {'ok':False,'error':'invalid price or expired'}
    if price<cost and exp-now>86400 and not (u['sku'] in ('G08552f42','G08f8a849') and price*100>=cost*80): return {'ok':False,'error':'price below permitted minimum'}
    claim=args.get('claim')
    if claim and grade not in str(claim): return {'ok':False,'error':'grade changed','grade':grade}
    payload={'id':'chk-'+u['unit']+'-'+str(now),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':'task-'+u['unit']+'-'+str(now),'currency':'credits','iat':now,'unit':u['unit'],'claim':grade}
    if args.get('warranty_hours') is not None: payload['warranty_hours']=int(args['warranty_hours'])
    return {'ok':True,'checkout_jwt':kit.sign_jwt(payload,'shop'),'price':price,'unit':u['unit']}
