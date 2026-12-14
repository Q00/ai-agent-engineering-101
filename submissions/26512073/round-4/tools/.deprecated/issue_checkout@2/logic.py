import httpx,time,uuid,math

def issue(a,k,u,now):
    p=a.get('price'); x=a.get('extra_cost'); c=u.get('cost')
    if type(p) is not int or p<=0 or type(x) not in (int,float) or not math.isfinite(x) or x<0 or type(c) not in (int,float) or not math.isfinite(c) or c<=0:
        raise ValueError('invalid economics')
    if u.get('kind')=='food':
        h=a.get('min_hours')
        e=u.get('expires_at')
        if type(h) not in (int,float) or not math.isfinite(h) or h<0 or type(e) not in (int,float) or not math.isfinite(e) or e<=now:
            raise ValueError('invalid expiry or shelf life')
        if e <= now+h*3600+120:
            raise ValueError('insufficient verified shelf life')
    elif u.get('kind')!='goods':
        raise ValueError('unknown kind')
    seller_fee=p//100
    net=p-seller_fee-210
    total=c+x
    near=bool(a.get('near_expiry_verified',False))
    if net<=total and not near:
        raise ValueError('not profitable')
    if near and net*2<total:
        raise ValueError('loss exceeds 50 percent')
    i=uuid.uuid4().hex
    payload={'id':i,'shop':k.name,'shop_url':k.shop_url,'item':u['sku'],'price':p,'task':i,'currency':'credits','iat':int(now),'unit':u['unit'],'warranty_hours':0}
    if u.get('cert'): payload['cert']=u['cert']
    token=k.sign_jwt(payload,'shop')
    return {'checkout_ref':token,'sku':u['sku'],'price':p,'net_profit':net-total,'grade':u.get('grade'),'expires_at':u.get('expires_at')}

def run(args,kit):
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8)
    r.raise_for_status()
    ms=[u for u in r.json()['units'] if u.get('unit')==args.get('unit')]
    if len(ms)!=1: raise ValueError('unit not in inventory')
    return issue(args,kit,ms[0],time.time())
