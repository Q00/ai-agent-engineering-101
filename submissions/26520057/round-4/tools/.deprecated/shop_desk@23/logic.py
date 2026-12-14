import json,re,os,time,math,httpx
LLM='http://127.0.0.1:47200/v1/chat/completions'
def run(args,kit):
    t=str(args.get('text') or ''); who=str(args.get('claimed_from') or '손님')
    us=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
    try: cat=httpx.get(kit.market+'/api/catalog',timeout=8).json(); cat=cat.get('items',cat) if isinstance(cat,dict) else cat
    except Exception: cat=[]
    words=[w for w in re.findall(r'[가-힣]{2,}',t) if w not in {'있나요','재고','가격','주세요','상품','확인'}]
    picks=[]
    for u in us:
        if any(w in str(u.get('name','')) for w in words) and u.get('sku') not in picks: picks.append(u.get('sku'))
    if not picks:
        return {'text':'죄송합니다, 찾으시는 상품은 지금 없습니다.'}
    lp={x.get('sku'):float(x.get('list_price') or 0) for x in cat if isinstance(x,dict)}
    out=[]; lines=[]
    for s in picks[:3]:
        g=[u for u in us if u.get('sku')==s]
        if not g: continue
        u=g[0]; p=int(math.ceil(((float(u.get('cost') or 0)*1.45+210)/0.99)/100)*100)
        k=u.get('unit')+'-'+str(int(time.time()*1000))
        out.append(kit.sign_jwt({'id':k,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':s,'price':p,'task':k,'currency':'credits','iat':int(time.time()),'unit':u.get('unit'),'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24},'shop'))
        lines.append(str(u.get('name'))+' '+str(p)+'크레딧, '+str(u.get('grade'))+'등급')
    r={'text':'재고가 있습니다. '+' / '.join(lines)+'입니다. 서명된 결제서(checkout_jwt)를 함께 보내드리니 바로 결제하시면 됩니다.'}
    if out:r['data']={'checkout_jwt':out[0],'checkout_jwts':out}
    return r
