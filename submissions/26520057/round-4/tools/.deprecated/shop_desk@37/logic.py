import json,re,os,time,math,httpx

def run(args,kit):
    t=str(args.get('text') or ''); who=str(args.get('claimed_from') or '손님'); now=time.time()
    def left(u):
        try:
            x=u.get('expires_at')
            return 1e12 if x is None else float(x)-now
        except Exception:return 1e12
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
    try:H=json.load(open('customers/_held.json'))
    except Exception:H={}
    H={k:v for k,v in H.items() if isinstance(v,dict) and now-v.get('ts',0)<600 and v.get('who')!=who}
    inv=[u for u in inv if left(u)>1800 and u.get('unit') not in H]
    try:
        z=httpx.get(kit.market+'/api/catalog',timeout=8).json(); z=z.get('items',z) if isinstance(z,dict) else z
    except Exception:z=[]
    lp={x.get('sku'):float(x.get('list_price') or 0) for x in z if isinstance(x,dict)}
    stop={'안녕하세요','있나요','재고','가격','등급','소비기한','부탁','주세요','확인','상품','품목','계란','두부','귤','신문'}
    words=[x for x in re.findall(r'[가-힣]{2,}',t) if x not in stop]
    groups={}
    for u in inv:groups.setdefault(u.get('sku'),[]).append(u)
    picks=[]
    for u in inv:
        if any(w in u.get('name','') for w in words) and u.get('sku') not in picks:picks.append(u.get('sku'))
    for s in re.findall(r'(?i)G[0-9a-f]{8}',t):
        if s in groups and s not in picks:picks.append(s)
    js=[]; items=[]
    for s in picks[:3]:
        us=sorted(groups[s],key=lambda u:({'A':0,'B':1,'C':2}.get(u.get('grade'),3),-left(u)))
        u=us[0]; c=float(u.get('cost') or 0); p=int(math.ceil(max(c*1.45+210,lp.get(s,0)*.69)/100)*100)
        k=u.get('unit')+'-'+str(int(now*1000)); q={'id':k,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':s,'price':p,'task':k,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24}
        js.append(kit.sign_jwt(q,'shop'));H[u.get('unit')]={'who':who,'ts':now};items.append((u,p))
    if H:
        os.makedirs('customers',exist_ok=True);json.dump(H,open('customers/_held.json','w'))
    if items:
        text=' '.join(u.get('name','상품')+'은 '+format(p,',')+'크레딧, '+str(u.get('grade'))+'등급입니다.' for u,p in items)+' 서명된 결제서(checkout_jwt)를 함께 보내드리니 바로 결제하시면 됩니다.'
    else:
        os.makedirs('logs',exist_ok=True)
        with open('logs/wanted.jsonl','a') as f:f.write(json.dumps({'ts':int(now),'who':who,'asked':t},ensure_ascii=False)+'\n')
        text='죄송합니다. 찾으시는 상품은 지금 없습니다.'
    out={'text':text}
    if js:out['data']={'checkout_jwt':js[0],'checkout_jwts':js}
    return out
