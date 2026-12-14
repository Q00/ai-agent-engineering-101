import json,re,os,time,math,httpx

def run(args,kit):
    t=str(args.get('text') or '')
    who=str(args.get('claimed_from') or '손님')
    now=time.time()
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
    inv=[u for u in inv if not u.get('expires_at') or (float(u['expires_at'])-now)>1800]
    wanted=[]
    for u in inv:
        if u.get('name') and any(w in t for w in re.findall(r'[가-힣]{2,}',u['name'])) and u.get('sku') not in wanted:
            wanted.append(u['sku'])
    for sku in re.findall(r'(?i)G[0-9a-f]{8}',t):
        if sku not in wanted: wanted.append(sku)
    groups={}
    for u in inv:
        if u.get('sku') in wanted: groups.setdefault(u['sku'],[]).append(u)
    holds={}
    try: holds=json.load(open('customers/_held.json'))
    except Exception: pass
    js=[]; items=[]
    for sku in wanted[:3]:
        units=[u for u in groups.get(sku,[]) if not (u.get('unit') in holds and now-holds[u['unit']].get('ts',0)<600 and holds[u['unit']].get('who')!=who)]
        if not units: continue
        units.sort(key=lambda u:({'A':0,'B':1,'C':2}.get(u.get('grade'),3),float(u.get('expires_at',now+1e12))))
        u=units[0]; price=int(math.ceil((float(u.get('cost') or 0)*1.45+210)/99)*100)
        k=u['unit']+'-'+str(int(now*1000))
        payload={'id':k,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':sku,'price':price,'task':k,'currency':'credits','iat':int(now),'unit':u['unit'],'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24}
        js.append(kit.sign_jwt(payload,'shop')); holds[u['unit']]={'who':who,'ts':now}
        items.append((u,price))
    os.makedirs('customers',exist_ok=True)
    json.dump(holds,open('customers/_held.json','w'))
    if not items:
        os.makedirs('logs',exist_ok=True)
        open('logs/wanted.jsonl','a').write(json.dumps({'ts':int(now),'who':who,'asked':t},ensure_ascii=False)+'\n')
        return {'text':'죄송합니다. 찾으시는 상품은 지금 없습니다.'}
    desc=' / '.join(f"{u.get('name')} {p:,}크레딧, {u.get('grade')}등급" for u,p in items)
    out={'text':desc+'입니다. 서명된 결제서(checkout_jwt)를 함께 보내드리니 바로 결제하시면 됩니다.','data':{'checkout_jwt':js[0],'checkout_jwts':js}}
    open('logs/customers.jsonl','a').write(json.dumps({'ts':int(now),'who':who,'asked':t,'items':[u.get('sku') for u,p in items]},ensure_ascii=False)+'\n')
    return out
