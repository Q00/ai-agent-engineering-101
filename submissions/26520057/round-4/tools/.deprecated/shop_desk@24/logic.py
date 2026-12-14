import json,re,os,time,math,httpx

def run(args,kit):
    t=str(args.get('text') or '')
    who=str(args.get('claimed_from') or '손님')
    now=time.time()
    us=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
    def hours(u):
        try:return (float(u.get('expires_at'))-now)/3600
        except:return None
    us=[u for u in us if hours(u) is None or hours(u)>0.5]
    try: holds=json.load(open('customers/_held.json'))
    except: holds={}
    holds={k:v for k,v in holds.items() if now-v.get('ts',0)<600}
    us=[u for u in us if u.get('unit') not in holds or holds[u['unit']].get('who')==who]
    try:
        c=httpx.get(kit.market+'/api/catalog',timeout=8).json(); c=c.get('items',c) if isinstance(c,dict) else c
        lp={x['sku']:float(x.get('list_price') or 0) for x in c if x.get('sku')}
    except: lp={}
    words=re.findall(r'[가-힣]{2,}',t)
    groups={}
    for u in us: groups.setdefault(u.get('sku'),[]).append(u)
    picks=[]
    for sku,items in groups.items():
        if any(w in items[0].get('name','') for w in words): picks.append(sku)
    picks=picks[:3]
    jwt=[]; facts=[]
    for sku in picks:
        arr=sorted(groups[sku],key=lambda x:({'A':0,'B':1,'C':2}.get(x.get('grade'),3),hours(x) or 999999))
        u=arr[0]; cost=float(u.get('cost') or 0); price=int(math.ceil(((cost*1.45+210)/.99)/100)*100)
        if lp.get(sku): price=min(price,int(math.ceil(max((cost*1.03+210)/.99,lp[sku]*.69)/100)*100))
        key=u['unit']+'-'+str(int(now*1000))
        payload={'id':key,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':sku,'price':price,'task':key,'currency':'credits','iat':int(now),'unit':u['unit'],'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24}
        jwt.append(kit.sign_jwt(payload,'shop')); holds[u['unit']]={'who':who,'ts':now}
        facts.append({'상품':u.get('name'),'SKU':sku,'개수':1,'개당':price,'등급':u.get('grade'),'소비기한_시간':int(hours(u)) if hours(u) is not None else None})
    os.makedirs('customers',exist_ok=True); json.dump(holds,open('customers/_held.json','w'))
    if not picks:
        os.makedirs('logs',exist_ok=True); open('logs/wanted.jsonl','a').write(json.dumps({'ts':int(now),'who':who,'asked':t},ensure_ascii=False)+'\n')
        text='죄송합니다. 찾으시는 상품은 지금 재고가 없습니다.'
        return {'text':text}
    text='문의하신 상품은 '+', '.join(f["상품"]+' '+str(f['개당'])+'크레딧, '+str(f['등급'])+'등급' for f in facts)+'입니다. 서명된 checkout_jwt를 함께 보내드리니 바로 결제하시면 됩니다.'
    return {'text':text,'data':{'checkout_jwt':jwt[0],'checkout_jwts':jwt}}
