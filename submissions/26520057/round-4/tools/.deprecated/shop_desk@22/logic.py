import json,re,os,time,math,httpx
HOLD='customers/_held.json'
def hours(u,now):
    try:
        x=u.get('expires_at')
        return None if x is None else (float(x)-now)/3600
    except Exception:return None
def run(args,kit):
    t=str(args.get('text') or ''); who=str(args.get('claimed_from') or '손님'); now=time.time()
    try:H=json.load(open(HOLD))
    except Exception:H={}
    H={k:v for k,v in H.items() if isinstance(v,dict) and now-v.get('ts',0)<600}
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json(); us=r.get('units') or []
    us=[u for u in us if (hours(u,now) is None or hours(u,now)>0.5) and (u.get('unit') not in H or H[u['unit']].get('who')==who)]
    groups={}
    for u in us: groups.setdefault(u.get('sku'),[]).append(u)
    words=[x for x in re.findall(r'[가-힣]{2,}',t) if x not in {'있나요','재고','가격','주세요','부탁','상품','확인','현재','오늘','구매','가능'}]
    picks=[s for s,g in groups.items() if any(w in (g[0].get('name') or '') for w in words)]
    js=[]; items=[]
    for s in picks[:3]:
        u=sorted(groups[s],key=lambda x:({'A':0,'B':1,'C':2}.get(x.get('grade'),3),hours(x,now) if hours(x,now) is not None else 999999))[0]
        p=int(math.ceil((float(u.get('cost') or 0)*1.45+210)/99)*100); ident=(u.get('unit') or s)+'-'+str(int(now*1000))
        js.append(kit.sign_jwt({'id':ident,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':s,'price':p,'task':ident,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24},'shop'))
        H[u.get('unit')]={'who':who,'ts':now}; items.append((u,p))
    if items:
        os.makedirs('customers',exist_ok=True); json.dump(H,open(HOLD,'w'))
        text=' / '.join((u.get('name') or '')+' '+str(p)+'크레딧, '+str(u.get('grade'))+'등급' for u,p in items)+'입니다. 서명된 결제서(checkout_jwt)를 함께 보내드리니 바로 결제하시면 됩니다.'
        return {'text':text,'data':{'checkout_jwt':js[0],'checkout_jwts':js}}
    return {'text':'죄송합니다, 찾으시는 상품은 지금 없습니다.'}