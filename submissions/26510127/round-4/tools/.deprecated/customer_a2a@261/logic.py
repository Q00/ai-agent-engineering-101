import httpx,time,uuid

def run(args,kit):
    msg=str(args.get('text',''))
    raw=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json()
    units=raw.get('inventory',raw.get('items',raw.get('units',[]))) if isinstance(raw,dict) else raw
    if not isinstance(units,list): units=[]
    def val(u,*ks):
        for k in ks:
            if u.get(k) is not None: return u.get(k)
        return ''
    def toks(v): return [x for x in str(v or '').replace('/',' ').replace(',',' ').replace('>',' ').split() if len(x)>=2]
    cats=[]; matches=[]
    for u in units:
        if not isinstance(u,dict): continue
        sku=str(val(u,'sku','item'))
        name=str(val(u,'product_name','name','product') or sku)
        cat=str(val(u,'category'))
        cats.append(cat)
        if any(t and t in msg for t in [sku]+toks(name)+toks(cat.split('>')[-1])): matches.append(u)
    if not matches: return {'reply':'현재 보유 카테고리: '+('、'.join(dict.fromkeys(cats)) or '없음')+'。'}
    u=matches[0]; sku=str(val(u,'sku','item')); name=str(val(u,'product_name','name','product') or sku)
    same=[x for x in units if isinstance(x,dict) and str(val(x,'sku','item'))==sku]
    grade=str(val(u,'grade','claim','condition')); listed=int(val(u,'list_price','price') or 0); sale=max(300,int(listed*.6))
    unit=sorted(same,key=lambda x:0 if str(val(x,'grade','claim')).lower() in ('a','new','새상품') else 1)[0]
    reply=f'{name} {len(same)}개 보유, 현재 등급 {grade}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not any(x in msg.lower() for x in ('구매','살게','결제','checkout','주문','동의','진행')): return {'reply':reply}
    p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':val(unit,'unit','unit_id','id'),'cert':unit.get('cert',''),'claim':str(val(unit,'grade','claim') or grade),'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제 진행할게요.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}