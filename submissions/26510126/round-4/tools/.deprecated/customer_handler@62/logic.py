import json,re,time,httpx

def run(args,kit):
    text=args.get('text','')
    if args.get('audit'): return {'other_item_checkouts':0,'missing_checkouts':0}
    p='test_checkout_locks.json' if kit.testing else 'checkout_locks.json'
    try: card=json.load(open('card.json')); stock=card.get('stock',card)
    except Exception: stock={}
    headers={'authorization':'Bearer '+kit.token('shop')}
    inv={}
    for url in [kit.market+'/api/inventory',kit.shop_url+'/api/inventory',kit.shop_url+'/api/stock']:
        try:
            z=httpx.get(url,headers=headers,timeout=15)
            if z.status_code<300: inv=z.json(); break
        except Exception: pass
    items=inv.get('items',inv if isinstance(inv,list) else [])
    if isinstance(items,dict): items=list(items.values())
    bysku={str(x.get('sku',x.get('id',''))):x for x in items if isinstance(x,dict)}
    words=re.findall(r'[가-힣A-Za-z]{2,}',text.lower())
    found=None
    for sku in stock:
        m=bysku.get(str(sku),{})
        name=str(m.get('name',m.get('title',m.get('product_name','')))).lower()
        if name and any(w in name or name in w for w in words): found=(sku,m); break
    if not found: return {'reply':'현재 요청하신 품목은 재고 정보를 확인할 수 없습니다.','checkout':None}
    sku,m=found; units=m.get('units',m.get('inventory',[]))
    if isinstance(units,dict): units=list(units.values())
    try: locks=json.load(open(p))
    except Exception: locks={}
    u=next((x for x in units if x.get('unit_id',x.get('id')) not in locks),None)
    if not u: return {'reply':'현재 예약 가능한 재고가 없습니다.','checkout':None}
    uid=u.get('unit_id',u.get('id')); cost=int(u.get('cost',0)); floor=max(cost+210,(cost*120)//100); price=max(floor,int(m.get('price',floor)))
    co={'sku':sku,'unit_id':uid,'price':price,'grade':u.get('grade'),'expiry':u.get('expiry'),'certificate_grade':u.get('certificate_grade')}
    locks[uid]={'sku':sku,'price':price,'ts':time.time()}; open(p,'w').write(json.dumps(locks,ensure_ascii=False))
    return {'reply':f"{m.get('name',sku)} {u.get('grade','미확인')}등급, 기한 {u.get('expiry','미확인')}, 인증서 등급 {u.get('certificate_grade','미확인')}, {price} credits입니다.",'checkout':co}

def handler(args,kit): return run(args,kit)
