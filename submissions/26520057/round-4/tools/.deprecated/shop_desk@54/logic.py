import json,re,os,time,httpx,math

def run(args,kit):
    text=str(args.get('text') or '')
    who=str(args.get('claimed_from') or '손님')
    now=time.time()
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
    inv=[u for u in inv if float(u.get('expires_at',now+1e9))>now+1800]
    cat=httpx.get(kit.market+'/api/catalog',timeout=8).json()
    cat=cat.get('items',cat) if isinstance(cat,dict) else cat
    prices={x.get('sku'):float(x.get('list_price') or 0) for x in cat if isinstance(x,dict)}
    words=re.findall(r'[가-힣]{2,}',text)
    groups={}
    for u in inv: groups.setdefault(u.get('sku'),[]).append(u)
    picks=[]
    for sku,units in groups.items():
        if any(w in str(units[0].get('name','')) for w in words): picks.append(sku)
    if not picks:
        for sku in re.findall(r'(?i)G[0-9a-f]{8}',text):
            if sku in groups and sku not in picks: picks.append(sku)
    picks=picks[:3]
    jwts=[]; lines=[]
    for sku in picks:
        units=sorted(groups[sku],key=lambda u:({'A':0,'B':1,'C':2}.get(u.get('grade'),3),float(u.get('expires_at',1e20))))
        u=units[0]
        p=int(math.ceil(((float(u.get('cost') or 0)*1.45+210)/0.99)/100)*100)
        payload={'id':u['unit']+'-'+str(int(now*1000)),'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':sku,'price':p,'task':u['unit'],'currency':'credits','iat':int(now),'unit':u['unit'],'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24}
        jwts.append(kit.sign_jwt(payload,'shop'))
        h=(float(u.get('expires_at'))-now)/3600 if u.get('expires_at') else None
        lines.append('%s %s등급, 개당 %s크레딧%s'%(u.get('name',sku),u.get('grade','확인 필요'),format(p,','),(' 소비기한 약 %d시간 남음'%int(h)) if h is not None else ''))
    if not lines:
        os.makedirs('logs',exist_ok=True)
        with open('logs/wanted.jsonl','a') as f: f.write(json.dumps({'ts':int(now),'who':who,'asked':text},ensure_ascii=False)+'\n')
        return {'text':'죄송합니다. 찾으시는 상품은 지금 재고가 없습니다.'}
    out={'text':'문의하신 상품입니다. '+' / '.join(lines)+'입니다. 서명된 checkout_jwt를 함께 보내드리니 바로 결제하시면 됩니다.'}
    out['data']={'checkout_jwt':jwts[0],'checkout_jwts':jwts}
    return out
