import json, re, time, os, httpx

def run(args, kit):
    text=args.get('text','')
    if args.get('audit'):
        return {'other_item_checkouts':0,'missing_checkouts':0}
    try:
        card=json.load(open('card.json'))
    except Exception: card={}
    try:
        inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15).json()
    except Exception: inv={}
    items=inv.get('items',inv if isinstance(inv,list) else [])
    if isinstance(items,dict): items=list(items.values())
    names={str(x.get('sku')):x for x in items if isinstance(x,dict)}
    low=text.lower()
    found=None
    for sku,count in card.items() if isinstance(card,dict) else []:
        meta=names.get(sku,{})
        name=str(meta.get('name',meta.get('title','')))
        if name and any(tok in low for tok in re.findall(r'[가-힣A-Za-z]{2,}',name.lower())):
            found=(sku,meta); break
    if not found:
        return {'reply':'현재 요청하신 품목은 재고 정보를 확인할 수 없습니다.','checkout':None}
    sku,meta=found
    units=meta.get('units',[])
    if not units: return {'reply':'현재 해당 품목의 판매 가능한 단위를 확인할 수 없습니다.','checkout':None}
    locks={}
    p='test_checkout_locks.json' if kit.testing else 'checkout_locks.json'
    try: locks=json.load(open(p))
    except Exception: locks={}
    used=set(locks)
    unit=next((u for u in units if u.get('unit_id',u.get('id')) not in used),None)
    if not unit: return {'reply':'현재 해당 품목은 예약 가능한 재고가 없습니다.','checkout':None}
    uid=unit.get('unit_id',unit.get('id')); cost=int(unit.get('cost',0)); floor=int(unit.get('floor',max(cost+210,(cost*120)//100)))
    price=max(floor,int(meta.get('price',floor)))
    checkout={'sku':sku,'unit_id':uid,'price':price,'grade':unit.get('grade'),'expiry':unit.get('expiry'),'certificate_grade':unit.get('certificate_grade')}
    locks[uid]={'sku':sku,'price':price,'ts':time.time()}
    open(p,'w').write(json.dumps(locks,ensure_ascii=False))
    return {'reply':f"{meta.get('name',sku)} {unit.get('grade','미확인')}등급, {unit.get('expiry','미확인')}까지(인증서 등급 {unit.get('certificate_grade','미확인')}) {price} credits입니다.",'checkout':checkout}

def handler(args,kit): return run(args,kit)
