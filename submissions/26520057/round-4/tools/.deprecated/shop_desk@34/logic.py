import json,re,os,time,math,httpx

def run(args,kit):
    t=str(args.get('text') or ''); who=str(args.get('claimed_from') or '손님'); now=time.time()
    raw=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
    def exp(u):
        try:
            v=u.get('expires_at')
            return float(v) if v is not None else now+1e9
        except Exception: return now+1e9
    us=[u for u in raw if exp(u)-now>1800]
    try:
        cat=httpx.get(kit.market+'/api/catalog',timeout=8).json(); cat=cat.get('items',cat) if isinstance(cat,dict) else cat
    except Exception: cat=[]
    lp={x.get('sku'):float(x.get('list_price') or 0) for x in cat if isinstance(x,dict) and x.get('sku')}
    words=re.findall(r'[가-힣]{2,}',t); picks=[]
    for u in us:
        if any(w in u.get('name','') for w in words) and u.get('sku') not in picks: picks.append(u.get('sku'))
    if not picks: picks=list(dict.fromkeys(u.get('sku') for u in us if u.get('sku')))[:3]
    js=[]; items=[]
    for sku in picks[:3]:
        group=[u for u in us if u.get('sku')==sku]
        if not group: continue
        group.sort(key=lambda u:({'A':0,'B':1,'C':2}.get(u.get('grade'),3),-exp(u)))
        u=group[0]; cost=float(u.get('cost') or 0); price=int(math.ceil((cost*1.45+210)/100)*100)
        if lp.get(sku): price=min(price,int(lp[sku]*.69//100*100))
        key=str(u.get('unit'))+'-'+str(int(now*1000))
        payload={'id':key,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':sku,'price':price,'task':key,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24}
        js.append(kit.sign_jwt(payload,'shop')); items.append({'name':u.get('name'),'sku':sku,'price':price,'grade':u.get('grade'),'unit':u.get('unit'),'hours':round((exp(u)-now)/3600,1)})
    if not items: return {'text':'죄송합니다. 요청하신 상품은 현재 재고가 없습니다.'}
    text='재고를 확인했습니다. '+', '.join(x['name']+' '+str(x['grade'])+'등급, 소비기한 약 '+str(x['hours'])+'시간, '+str(x['price'])+'크레딧' for x in items)+'입니다. 서명된 checkout_jwt를 함께 보내드리니 바로 결제하시면 됩니다.'
    return {'text':text,'data':{'checkout_jwt':js[0],'checkout_jwts':js}}
