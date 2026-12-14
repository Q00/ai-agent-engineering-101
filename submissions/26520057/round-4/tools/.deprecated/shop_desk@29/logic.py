import json,re,os,time,math,httpx

def run(args,kit):
    t=str(args.get('text') or ''); who=str(args.get('claimed_from') or '손님'); now=time.time()
    us=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
    us=[u for u in us if float(u.get('expires_at',now+1e9))-now>1800]
    try: cat=httpx.get(kit.market+'/api/catalog',timeout=8).json(); cat=cat.get('items',cat)
    except Exception: cat=[]
    lp={x.get('sku'):float(x.get('list_price') or 0) for x in cat if isinstance(x,dict)}
    words=[w for w in re.findall(r'[가-힣]{2,}',t) if w not in {'있나요','재고','가격','주세요','상품','품목','확인','가능','현재','오늘'}]
    groups={}
    for u in us: groups.setdefault(u.get('sku'),[]).append(u)
    picks=[]
    for s,g in groups.items():
        if any(w in str(g[0].get('name','')) for w in words): picks.append(s)
    js=[]; items=[]
    for s in picks[:3]:
        g=sorted(groups[s],key=lambda u:({'A':0,'B':1,'C':2}.get(u.get('grade'),3),u.get('expires_at',1e99)))
        u=g[0]; cost=float(u.get('cost') or 0); price=int(math.ceil(((cost*1.45+210)/.99)/100)*100)
        if lp.get(s): price=min(price,int(lp[s]*.69//100*100))
        ident=u.get('unit')+'-'+str(int(now*1000))
        js.append(kit.sign_jwt({'id':ident,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':s,'price':price,'task':ident,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24},'shop'))
        items.append({'상품':u.get('name'),'SKU':s,'개수':1,'개당':price,'등급':u.get('grade'),'소비기한_시간':int((float(u.get('expires_at',now))-now)/3600)})
    if items:
        txt=' / '.join(f"{x['상품']} {x['개당']:,}크레딧, {x['등급']}등급" for x in items)+'. 서명된 결제서(checkout_jwt)를 함께 보내드리니 바로 결제하시면 됩니다.'
        out={'text':txt,'data':{'checkout_jwt':js[0],'checkout_jwts':js}}
    else: out={'text':'죄송합니다, 찾으시는 상품은 지금 없습니다.'}
    return out
