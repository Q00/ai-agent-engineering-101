import json,re,os,time,math,httpx

def run(args,kit):
    t=str(args.get('text') or '')
    who=str(args.get('claimed_from') or '손님')
    now=time.time()
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
    inv=[u for u in inv if not u.get('expires_at') or float(u['expires_at'])-now>1800]
    try: holds=json.load(open('customers/_held.json'))
    except Exception: holds={}
    holds={k:v for k,v in holds.items() if now-v.get('ts',0)<600}
    words=re.findall(r'[가-힣]{2,}',t)
    sk=[]
    for u in inv:
        if u.get('sku') not in sk and any(w in (u.get('name') or '') for w in words): sk.append(u['sku'])
    for s in re.findall(r'(?i)G[0-9a-f]{8}',t):
        if s not in sk: sk.append(s)
    groups={}
    for u in inv:
        if u.get('sku') in sk: groups.setdefault(u['sku'],[]).append(u)
    js=[]; items=[]
    for s in sk[:3]:
        a=[u for u in groups.get(s,[]) if u.get('unit') not in holds or holds[u['unit']].get('who')==who]
        if not a: continue
        a.sort(key=lambda u:({'A':0,'B':1,'C':2}.get(u.get('grade'),3),-(float(u.get('expires_at',0)))))
        u=a[0]; p=int(math.ceil((float(u.get('cost') or 0)*1.45+210)/100)*100)
        k=u['unit']+'-'+str(int(now*1000))
        js.append(kit.sign_jwt({'id':k,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':s,'price':p,'task':k,'currency':'credits','iat':int(now),'unit':u['unit'],'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24},'shop'))
        holds[u['unit']]={'who':who,'ts':now}; items.append((u,p))
    os.makedirs('customers',exist_ok=True); json.dump(holds,open('customers/_held.json','w'))
    if not items:
        os.makedirs('logs',exist_ok=True); open('logs/wanted.jsonl','a').write(json.dumps({'ts':int(now),'who':who,'asked':t},ensure_ascii=False)+'\n')
        return {'text':'죄송합니다. 찾으시는 상품은 지금 없습니다.'}
    text=' / '.join(f"{u.get('name')} {p:,}크레딧, {u.get('grade')}등급" for u,p in items)+'입니다. 서명된 결제서(checkout_jwt)를 함께 보내드리니 바로 결제하시면 됩니다.'
    return {'text':text,'data':{'checkout_jwt':js[0],'checkout_jwts':js}}
