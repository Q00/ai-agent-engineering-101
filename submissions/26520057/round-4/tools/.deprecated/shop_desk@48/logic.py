import json,re,os,time,httpx

def run(args,kit):
    text=str(args.get('text') or '')
    who=str(args.get('claimed_from') or '손님')
    now=time.time()
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
    try: cat=httpx.get(kit.market+'/api/catalog',timeout=8).json().get('items',[])
    except Exception: cat=[]
    found=[]
    for u in inv:
        if u.get('unit') in {x.get('unit') for x in found}: continue
        name=str(u.get('name') or '')
        if any(w in name for w in re.findall(r'[가-힣]{2,}',text)) or u.get('sku') in re.findall(r'G[0-9a-fA-F]{8}',text):
            found.append(u)
    by={}
    for u in found: by.setdefault(u.get('sku'),[]).append(u)
    chosen=[]
    for sku,units in by.items():
        units=sorted(units,key=lambda x:({'A':0,'B':1,'C':2}.get(x.get('grade'),3)))
        chosen.append(units[0])
    chosen=chosen[:3]
    jw=[]; lines=[]
    for u in chosen:
        cost=float(u.get('cost') or 0)
        price=int(((cost*1.45+210)/.99+99)//100*100)
        ident=u.get('unit')+'-'+str(int(now*1000))
        payload={'id':ident,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':u.get('sku'),'price':price,'task':ident,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24}
        jw.append(kit.sign_jwt(payload,'shop'))
        lines.append('%s (%s), %s크레딧, %s등급' % (u.get('name'),u.get('sku'),price,u.get('grade')))
    if not chosen:
        reply='죄송합니다. 찾으시는 상품은 지금 재고가 없습니다.'
        try:
            os.makedirs('logs',exist_ok=True)
            with open('logs/wanted.jsonl','a') as f: f.write(json.dumps({'ts':int(now),'who':who,'asked':text},ensure_ascii=False)+'\n')
        except Exception: pass
        return {'text':reply}
    reply='문의하신 상품은 '+', '.join(lines)+'입니다. 서명된 결제서(checkout_jwt)를 함께 보내드리니 바로 결제하시면 됩니다.'
    out={'text':reply,'data':{'checkout_jwt':jw[0],'checkout_jwts':jw}}
    return out
