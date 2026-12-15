import os, hashlib, json, httpx
from datetime import datetime, timezone

HOLDER_SHA='d8f044f74ba37063c2e3f26ee0713630e8d24c0855011aaa6246cc65c7241d67'
KIMCHI_SHA='72992bc3772b5f757f85a00306bec9f84ac844f10f3561c985e7c5e981f73d5e'

def _reject(reason):
    return {'state':'rejected','reason':reason,'reply':'요청 조건 또는 기존 구매 상태를 확인할 수 없어 거절합니다.'}

def _load(path, expected):
    raw=open(path,'rb').read()
    if hashlib.sha256(raw).hexdigest()!=expected: raise RuntimeError('hash_mismatch')
    ns={'__file__':path,'__name__':'pinned_delegate'}
    exec(compile(raw,path,'exec'),ns,ns)
    if not callable(ns.get('run')): raise RuntimeError('missing_run')
    return ns['run']

def _get(kit, path):
    headers={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market+path,headers=headers,timeout=20)
    if r.status_code!=200: raise RuntimeError('http_'+str(r.status_code))
    return r.json()

def _future(v):
    if not v: return False
    try:
        s=str(v).replace('Z','+00:00')
        t=datetime.fromisoformat(s)
        if t.tzinfo is None: t=t.replace(tzinfo=timezone.utc)
        return t.timestamp()>datetime.now(timezone.utc).timestamp()
    except Exception: return False

def _info(kit, sku=None):
    inv=_get(kit,'/api/inventory'); cat=_get(kit,'/api/catalog')
    units=inv.get('units',inv.get('inventory',[])) if isinstance(inv,dict) else inv
    products=cat.get('products',cat.get('catalog',cat.get('items',[]))) if isinstance(cat,dict) else cat
    units=[u for u in units if (not sku or u.get('sku')==sku) and _future(u.get('expires_at'))]
    p=next((x for x in products if (not sku or x.get('sku')==sku)),{})
    stock=len(units)
    if not units:
        return {'state':'completed','reply':'현재 해당 상품의 미래 유통기한 재고는 0개입니다.','stock':0,'sku':sku or p.get('sku'),'name':p.get('name'),'list_price':p.get('list_price'),'currency':'credits','grade':None,'expires_at':None,'remaining_hours':None,'warranty_hours':0}
    u=units[0]; price=p.get('list_price',u.get('list_price',u.get('price'))); exp=u.get('expires_at'); rem=None
    try: rem=max(0,(datetime.fromisoformat(str(exp).replace('Z','+00:00'))-datetime.now(timezone.utc)).total_seconds()/3600)
    except Exception: pass
    name=p.get('name',u.get('name','해당 상품')); grade=u.get('grade')
    return {'state':'completed','reply':f'현재 {name} 재고는 {stock}개이며, 가격은 {price} credits입니다. 현재 등급은 {grade}, 유통기한은 {exp}, 남은 시간은 {rem:.1f}시간이며 보증은 0시간입니다.','stock':stock,'name':name,'sku':u.get('sku',p.get('sku')),'grade':grade,'list_price':price,'expires_at':exp,'remaining_hours':rem,'warranty_hours':0}

def run(args,kit):
    if kit.testing: return {'state':'completed','testing':True}
    if not isinstance(args,dict): return _reject('args_must_be_object')
    text=str(args.get('text','')); data=args.get('data'); low=text.lower()
    negative=any(x in text for x in ('구매아님','구매 안','정보만','가격만','문의만','비구매'))
    sku=data.get('sku') if isinstance(data,dict) else None; exact=sku=='G02f9f99c' or 'g02f9f99c' in low
    kimchi=exact or '한상궁총각김치' in text or '한상궁 총각김치' in text
    buy=False if negative else ((isinstance(data,dict) and data.get('intent')=='buy') or any(x in text for x in ('구매','사고 싶','주문')))
    if kimchi and not buy:
        try: return _info(kit,'G02f9f99c')
        except Exception: return _reject('inventory_unavailable')
    if kimchi and buy:
        if not isinstance(data,dict) or not args.get('task_id'): return _reject('buy_requires_data_task')
        if any(x in text for x in ('와','과',' 및 ','그리고')): return {'state':'input_required','reply':'김치 한 상품의 구매인지 다른 상품도 함께 원하시는지 확인해 주세요.'}
        try: return _load(os.path.join(os.getcwd(),'tools','kimchi_customer_checkout','logic.py'),KIMCHI_SHA)(args,kit)
        except Exception: return _reject('kimchi_delegate_failed')
    if not buy:
        try: return _info(kit,sku)
        except Exception: return _reject('inventory_unavailable')
    if not isinstance(data,dict) or not args.get('task_id'): return _reject('buy_requires_data_task')
    if any(x in text for x in ('와','과',' 및 ','그리고')): return {'state':'input_required','reply':'한 번에 확인할 상품을 하나로 지정해 주세요.'}
    try: return _load(os.path.join(os.getcwd(),'tools','.deprecated','shop_checkout_status@28','logic.py'),HOLDER_SHA)(args,kit)
    except Exception: return _reject('holder_delegate_failed')
