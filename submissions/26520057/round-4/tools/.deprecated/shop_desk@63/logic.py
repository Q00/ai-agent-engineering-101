import json,os,re,time,httpx

def run(args,kit):
    text=str(args.get('text') or ''); who=str(args.get('claimed_from') or '손님'); now=time.time()
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
    def expiry(u):
        try: return float(u.get('expires_at'))
        except (TypeError,ValueError): return now+86400
    inv=[u for u in inv if expiry(u)-now>1800]
    try: held=json.load(open('customers/_held.json'))
    except Exception: held={}
    held={k:v for k,v in held.items() if isinstance(v,dict) and (now-v.get('ts',0)<600 or v.get('who')==who)}
    inv=[u for u in inv if u.get('unit') not in held or held[u['unit']].get('who')==who]
    try:
        cat=httpx.get(kit.market+'/api/catalog',timeout=8).json().get('items',[]); lp={x.get('sku'):float(x.get('list_price') or 0) for x in cat}
    except Exception: lp={}
    words=[w for w in re.findall(r'[가-힣]{2,}',text) if w not in {'있나요','재고','가격','주세요','상품','품목','부탁','확인','현재','오늘','필요','구매','판매','알려주세요'}]
    groups={}
    for u in inv: groups.setdefault(u.get('sku'),[]).append(u)
    explicit={x.lower() for x in re.findall(r'G[0-9a-fA-F]{8}',text)}
    picks=[]
    for sku,us in groups.items():
        if sku.lower() in explicit or any(w in us[0].get('name','') for w in words): picks.append(sku)
    picks=picks[:3]; jwts=[]; items=[]
    for sku in picks:
        us=sorted(groups[sku],key=lambda u:({'A':0,'B':1,'C':2}.get(u.get('grade'),3),expiry(u)))
        u=us[0]; cost=float(u.get('cost') or 0); price=int(((cost*1.45+210)/.99+99)//100*100)
        if lp.get(sku): price=min(price,int(lp[sku]*.69//100*100))
        ident=str(u.get('unit'))+'-'+str(int(now*1000)); payload={'id':ident,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':sku,'price':price,'task':ident,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24}
        jwts.append(kit.sign_jwt(payload,'shop')); held[u['unit']]={'who':who,'ts':now}; items.append((u,price))
    os.makedirs('customers',exist_ok=True); json.dump(held,open('customers/_held.json','w'))
    if not items:
        os.makedirs('logs',exist_ok=True); open('logs/wanted.jsonl','a').write(json.dumps({'ts':int(now),'who':who,'asked':text},ensure_ascii=False)+'\n'); return {'text':'죄송합니다. 찾으시는 상품은 지금 재고가 없습니다.'}
    desc=' / '.join(f'{u.get("name")} {p:,}크레딧, {u.get("grade")}등급' for u,p in items)
    return {'text':desc+'입니다. 서명된 checkout_jwt를 함께 보내드리니 바로 결제하시면 됩니다.','data':{'checkout_jwt':jwts[0],'checkout_jwts':jwts}}
