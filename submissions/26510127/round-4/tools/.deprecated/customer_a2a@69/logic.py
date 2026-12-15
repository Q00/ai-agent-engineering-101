import httpx, time, uuid, re

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20)
    inv = r.json()
    units = inv.get('inventory', inv if isinstance(inv, list) else [])
    def val(u,*ks):
        for k in ks:
            if k in u and u[k] is not None: return u[k]
        return None
    def words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s or '')))
    matches=[]
    for u in units:
        sku=val(u,'sku','item')
        name=val(u,'product_name','name','product')
        cat=val(u,'category')
        tail=str(cat or '').split('>')[-1].split('/')[-1].strip()
        if sku and (str(sku) in text or words(name)&words(text) or words(tail)&words(text)):
            matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=val(u,'category')
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(map(str,cats))}
    bysku={}
    for u in matches: bysku.setdefault(str(val(u,'sku','item')),[]).append(u)
    lines=[]
    for sku, arr in bysku.items():
        arr.sort(key=lambda x: str(val(x,'grade','claim','condition') or ''), reverse=True)
        u=arr[0]; lp=int(val(u,'list_price','price','list') or 0); sale=max(300, int(lp*0.6))
        lines.append(f"{val(u,'product_name','name','product')}({sku}) {len(arr)}개, 현재 등급 {val(u,'grade','claim','condition')}, 마감 정리 세일 {sale} credits(정가 {lp} credits)")
    reply='\n'.join(lines)+'\n새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다. 구매 동의 또는 checkout을 요청하시면 진행하겠습니다.'
    agree=any(x in text.lower() for x in ['구매','결제','checkout','살게','동의','주문'])
    out={'reply':reply}
    if agree:
        sku=list(bysku)[0]; arr=bysku[sku]; arr.sort(key=lambda x: str(val(x,'grade','claim','condition') or ''), reverse=True); u=arr[0]
        lp=int(val(u,'list_price','price','list') or 0); price=max(300,int(lp*0.6)); wid=val(u,'unit_id','unit','id'); grade=val(u,'grade','claim','condition'); cert=val(u,'cert')
        p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':wid,'cert':cert,'claim':grade,'warranty_hours':72,'private':True}
        out['data']={'checkout_jwt':kit.sign_jwt(p,'shop')}
    return out