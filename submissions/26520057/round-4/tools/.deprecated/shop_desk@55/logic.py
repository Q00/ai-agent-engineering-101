import json,re,os,time,math,httpx

def run(args,kit):
    t=str(args.get('text') or ''); who=str(args.get('claimed_from') or '손님'); now=time.time()
    us=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
    try: cat=httpx.get(kit.market+'/api/catalog',timeout=8).json(); cat=cat.get('items',cat) if isinstance(cat,dict) else cat
    except Exception: cat=[]
    lp={x.get('sku'):float(x.get('list_price') or 0) for x in cat if isinstance(x,dict) and x.get('sku')}
    stop={'안녕하세요','있나요','재고','가격','등급','소비기한','부탁','주세요','확인','상품','품목','가게','손님','가능','판매','구매','신선','같은','정도','찾고','찾습니다','있어요'}
    part=('에서','하고','이나','이랑','으로','부터','까지','과','와','이','가','을','를','은','는','도','랑','나','로','만','의','요')
    def norm(w):
        for x in part:
            if w.endswith(x) and len(w)-len(x)>=2:return w[:-len(x)]
        return w
    def hours(u):
        try:return (float(u.get('expires_at'))-now)/3600
        except:return None
    def price(u):
        c=float(u.get('cost') or 0); p=math.ceil((c*1.45+210)/0.99/100)*100
        if lp.get(u.get('sku')): p=min(p,max(math.ceil((c*1.03+210)/0.99/100)*100,math.ceil(lp[u['sku']]*.69/100)*100))
        if hours(u) is not None and hours(u)<12:p=max(math.ceil((c*1.03+210)/0.99/100)*100,math.ceil(p*.85/100)*100)
        return int(p)
    groups={}
    for u in us:
        if hours(u) is None or hours(u)>.5:groups.setdefault(u.get('sku'),[]).append(u)
    words=[]
    for w in re.findall(r'[가-힣]{2,}',t):
        w=norm(w)
        if w not in stop and w not in words:words.append(w)
    picks=[]
    for w in words:
        for s,g in groups.items():
            if any(w in str(x.get('name','')) for x in g) and s not in picks:picks.append(s)
        if len(picks)>=3:break
    for s in re.findall(r'(?i)G[0-9a-f]{8}',t):
        s='G'+s[1:].lower()
        if s in groups and s not in picks:picks.insert(0,s)
    js=[]; items=[]
    for s in picks[:3]:
        g=sorted(groups[s],key=lambda x:({'A':0,'B':1,'C':2}.get(x.get('grade'),3),-(hours(x) or 99999)))
        u=g[0]; p=price(u)
        ident=u.get('unit')+'-'+str(int(now*1000))
        payload={'id':ident,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':s,'price':p,'task':ident,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24}
        js.append(kit.sign_jwt(payload,'shop'))
        h=hours(u); items.append({'상품':u.get('name'),'SKU':s,'개수':1,'개당':p,'등급':u.get('grade'),'소비기한_시간':int(h) if h is not None else None})
    if items:
        plain=' / '.join(f"{x['상품']} ({x['SKU']}) {x['개수']}개, 개당 {x['개당']:,}크레딧, {x['등급']}등급" for x in items)+'. 서명된 결제서(checkout_jwt)를 함께 보내드리니 바로 결제하시면 됩니다.'
        out={'text':plain,'data':{'checkout_jwt':js[0],'checkout_jwts':js}}
    else:
        out={'text':'죄송합니다, 찾으시는 상품은 지금 없습니다.'}
    return out