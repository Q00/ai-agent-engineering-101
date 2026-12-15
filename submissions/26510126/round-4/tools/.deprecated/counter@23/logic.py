import time, uuid, re, httpx

def valid_sku(v):
    s=str(v or '')
    return len(s)==8 and s[0].lower()=='g' and all(c.lower() in '0123456789abcdef' for c in s[1:])

def run(args, kit):
    text=str(args.get('text') or '')
    raw=args.get('data'); data=raw if isinstance(raw,dict) else {}
    structured=data.get('checkout') is True
    if not structured:
        m=re.search(r'\b[gG][0-9a-fA-F]{7}\b',text)
        if not m or not re.search(r'(구매하|주문하|결제하|살게|사겠|사고 싶|구입하)',text): return {'defer':True}
        data=dict(data); data.update({'checkout':True,'sku':m.group(0)})
    sku=str(data.get('sku') or '').lower()
    if not valid_sku(sku): return {'defer':True}
    if data.get('qty',1)!=1 or any(data.get(k) not in (None,'',1) for k in ('option','size','color','condition','fit')): return {'defer':True}
    if not structured and re.search(r'(사이즈|색상|컬러|옵션|상태|컨디션|착화감|핏|여러|\b[2-9]\b|두 개|2개)',text,re.I): return {'defer':True}
    grade=str(data.get('grade') or '').upper()
    if grade and grade not in ('A','B','C'): return {'defer':True}
    try:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); stock=r.json().get('units',[])
    except (httpx.HTTPError,ValueError,TypeError): return {'defer':True}
    now=int(time.time())
    cs=[u for u in stock if str(u.get('sku','')).lower()==sku and (not grade or str(u.get('grade','')).upper()==grade) and (not u.get('expires_at') or u['expires_at']>now+3700)]
    for u in sorted(cs,key=lambda x:(str(x.get('grade','')),x.get('expires_at') or float('inf'))):
        p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':int(u['list_price']),'task':str(args.get('task_id') or args.get('context_id') or uuid.uuid4()),'currency':'credits','iat':now,'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':0}
        if data.get('private') is True:p['private']=True
        try: jwt=kit.sign_jwt(p,'shop')
        except Exception as e:
            if any(x in str(e).lower() for x in ('held','reserved')): continue
            return {'defer':True}
        return {'reply':f"{u['sku']} {u['grade']}급 1개, {p['price']:,}원입니다. 등급은 시장 재고 기록 기준이에요. 결제서는 1시간 안에 사용해 주세요.",'data':{'checkout_jwt':jwt},'state':'completed'}
    return {'defer':True}
