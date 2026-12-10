import httpx,time,uuid,re

def run(args,kit):
    text=(args.get('text') or '').strip()
    try:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
        r.raise_for_status(); raw=r.json(); units=raw.get('data',raw).get('units',[]) if isinstance(raw.get('data',raw),dict) else []
    except Exception:
        return {'reply':'안녕하세요. 지금 재고 확인이 어려워요. 잠시 뒤 다시 문의해 주시겠어요?','state':'input_required'}
    now=time.time(); units=[u for u in units if u.get('kind')!='food' or not u.get('expires_at') or u.get('expires_at')>now]
    if not units:
        return {'reply':'현재 판매 가능한 재고가 없습니다. 찾으시는 물건을 말씀해 주시면 준비해 보겠습니다.','state':'input_required'}
    low=text.lower(); matches=[]
    for u in units:
        name=str(u.get('name','')); sku=str(u.get('sku',''))
        words=[w.lower() for w in re.findall(r'[\w가-힣]+',name) if len(w)>=2]
        if sku.lower() in low or name.lower() in low or any(w in low for w in words): matches.append(u)
    if not matches:
        names='; '.join(str(u.get('name',''))+' ('+str(u.get('sku',''))+')' for u in units)
        return {'reply':'안녕하세요. 현재 재고는 '+names+'입니다. 찾으시는 상품명이나 SKU를 알려주세요.','state':'input_required'}
    u=matches[0]; cost=int(u.get('cost',0)); price=max(int(u.get('list_price',4500)),int((cost+210)/0.99)+1)
    wants=any(w in low for w in ['구매','주문','결제','살게','사겠습니다','사고 싶','구입','checkout','buy'])
    if not wants: return {'reply':f"안녕하세요. {u.get('name')} {u.get('grade','')}급 재고가 있습니다. 한 개 {price:,}크레딧입니다. 구매를 원하시면 말씀해 주세요.",'state':'input_required'}
    task=str(uuid.uuid4()); payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':task,'currency':'credits','iat':int(time.time()),'unit':u.get('unit',1),'cert':u.get('cert'),'claim':u.get('grade')}
    return {'reply':f"네, {u.get('name')} {u.get('grade','')}급 한 개 {price:,}크레딧 주문 확인했습니다. 서명된 체크아웃으로 결제해 주세요.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
