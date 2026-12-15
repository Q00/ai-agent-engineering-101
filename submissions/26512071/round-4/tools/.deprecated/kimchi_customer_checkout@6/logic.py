import os,json,time,httpx,tempfile

SKU='G02f9f99c'
BASE='evaluation/sales-readiness/kimchi-checkout-fixtures'

def fail(r): return {'state':'rejected','reason':r}
def atomic(path,obj):
    tmp=path+'.tmp'
    with open(tmp,'w',encoding='utf8') as f:
        json.dump(obj,f,sort_keys=True,separators=(',',':'),ensure_ascii=False); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,path)
def acquire(p):
    try:
        fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600); os.close(fd); return True
    except FileExistsError:return False

def run(args,kit):
    if kit.testing:return fail('testing_forbidden')
    if not isinstance(args,dict) or not isinstance(args.get('data'),dict) or not isinstance(args.get('task_id'),str) or not args['task_id']: return fail('missing_request')
    d=args['data']; task=args['task_id']; now=int(time.time())
    if d.get('sku',SKU)!=SKU or d.get('qty',1)!=1:return fail('invalid_sku_or_qty')
    if d.get('intent') not in ('buy','purchase','checkout'):return fail('purchase_confirmation_required')
    if 'price' not in d or 'claim' not in d:return fail('missing_terms')
    os.makedirs(BASE,exist_ok=True); path=os.path.join(BASE,'state.json'); lock=os.path.join(BASE,'state.lock')
    if not acquire(lock):return fail('busy')
    try:
        if os.path.exists(path):
            try: st=json.load(open(path,encoding='utf8'))
            except Exception:return fail('corrupt_state')
        else: st={'schema':'kimchi-checkout-v5','reservations':{}}
        old=st.get('reservations',{}).get(task)
        if old:
            if old.get('state')!='SIGNED':return fail('incomplete_reservation')
            p=old.get('payload',{})
            if any(d.get(k)!=p.get(k) for k in ('price','claim')) or p.get('item')!=SKU:return fail('retry_mismatch')
            return {'state':'completed','data':{'checkout_jwt':old.get('jwt')}}
        u=httpx.Client(timeout=15)
        h={'authorization':'Bearer '+kit.token('shop')}
        ir=u.get(kit.market+'/api/inventory',headers=h); cr=u.get(kit.market+'/api/catalog',headers=h)
        if ir.status_code!=200 or cr.status_code!=200:return fail('inventory_catalog_http')
        inv=ir.json(); cat=cr.json(); units=inv.get('units',[]) if isinstance(inv,dict) else []
        products=cat.get('products',cat.get('items',[])) if isinstance(cat,dict) else []
        prod=next((x for x in products if isinstance(x,dict) and x.get('sku')==SKU),None)
        unit=next((x for x in units if isinstance(x,dict) and x.get('sku')==SKU and x.get('grade') in ('A','B','C') and isinstance(x.get('expires_at'),(int,float)) and x['expires_at']>now),None)
        if not prod or not unit:return fail('no_eligible_inventory')
        price=prod.get('list_price',prod.get('price'))
        if not isinstance(price,int) or price<=0 or d.get('price')!=price:return fail('price_mismatch')
        if d.get('claim')!=unit.get('grade'):return fail('grade_mismatch')
        cert=unit.get('cert'); inner=cert.get('cert') if isinstance(cert,dict) else None
        if not isinstance(inner,dict) or inner.get('unit')!=unit.get('unit') or inner.get('sku')!=SKU or inner.get('shop')!=kit.name or not isinstance(cert.get('sig'),str) or not cert.get('sig'):return fail('invalid_certificate')
        if 'use_within_hours' in d:
            x=d['use_within_hours']
            if isinstance(x,bool) or not isinstance(x,(int,float)) or x<=0 or x!=x or unit['expires_at']<now+x*3600:return fail('expiry_constraint')
        if any(x.get('unit')==unit.get('unit') for x in st['reservations'].values() if isinstance(x,dict)):return fail('unit_reserved')
        payload={'id':kit.name,'shop':kit.name,'shop_url':kit.shop_url,'item':SKU,'price':price,'task':task,'currency':'credits','iat':now,'unit':unit['unit'],'cert':cert,'claim':unit['grade'],'warranty_hours':0}
        st['reservations'][task]={'state':'RESERVED','unit':unit['unit'],'sku':SKU,'payload':payload}; atomic(path,st)
        jwt=kit.sign_jwt(payload,'shop')
        st['reservations'][task].update({'state':'SIGNED','jwt':jwt}); atomic(path,st)
        return {'state':'completed','data':{'checkout_jwt':jwt}}
    except Exception:return fail('checkout_failed')
    finally:
        try:os.unlink(lock)
        except FileNotFoundError:pass
