import time,uuid,math,datetime
import httpx

def run(args,kit):
    if not isinstance(args,dict) or args.get('authorization')!='approved': return {'ok':False,'error':'explicit operator authorization required'}
    unit=args.get('unit'); sku=args.get('sku'); price=args.get('price')
    if not isinstance(unit,str) or not unit.strip() or not isinstance(sku,str) or not sku.strip() or isinstance(price,bool) or not isinstance(price,int) or price<214: return {'ok':False,'error':'invalid unit, SKU or price; price must cover settlement deductions'}
    try:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); data=r.json()
        units=data.get('units') if isinstance(data,dict) else None
        if not isinstance(units,list): raise ValueError('invalid inventory')
        matches=[u for u in units if isinstance(u,dict) and u.get('unit')==unit]
        if len(matches)!=1: return {'ok':False,'error':'unit not uniquely present in owned inventory'}
        u=matches[0]
        if u.get('sku')!=sku or 'expires_at' not in u: return {'ok':False,'error':'SKU or expiry not verified'}
        exp=u['expires_at']
        if exp is None:
            if u.get('kind')!='goods': return {'ok':False,'error':'expiry not verified'}
        else:
            if isinstance(exp,bool): raise ValueError('expiry')
            if isinstance(exp,(int,float)): t=float(exp)
            elif isinstance(exp,str):
                try: t=float(exp)
                except ValueError:
                    dt=datetime.datetime.fromisoformat(exp.replace('Z','+00:00'))
                    if dt.tzinfo is None: raise ValueError('timezone')
                    t=dt.timestamp()
            else: raise ValueError('expiry')
            if not math.isfinite(t) or t<=time.time(): return {'ok':False,'error':'expired or invalid expiry'}
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit}
        if u.get('cert') is not None: payload['cert']=u['cert']
        token=kit.sign_jwt(payload,'shop')
        return {'ok':True,'checkout_jwt':token,'unit':unit,'sku':sku,'price':price,'notice':'Inventory may change; buyer must use official settlement. No payment or settlement has been made.'}
    except Exception:
        return {'ok':False,'error':'inventory verification or signing failed'}
