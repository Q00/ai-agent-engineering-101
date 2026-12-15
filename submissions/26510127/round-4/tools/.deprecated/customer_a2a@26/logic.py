import httpx, time, re, uuid

def pick(o,*ks,d=None):
    if not isinstance(o,dict): return d
    for k in ks:
        if o.get(k) is not None: return o[k]
    return d

def run(args,kit):
    r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
    r.raise_for_status(); raw=r.json(); inv=raw if isinstance(raw,list) else next((raw.get(k,[]) for k in ('inventory','items','units','data') if isinstance(raw.get(k),list)),[])
    groups={}
    for u in inv:
        s=pick(u,'sku','item','product_sku')
        if s: groups.setdefault(str(s),[]).append(u)
    text=str(args.get('text','')); found=[]
    for sku,us in groups.items():
        u=us[0]; name=str(pick(u,'product_name','name','title',d='')); cat=str(pick(u,'category','category_name',d='')); last=re.split(r'[/ >]',cat)[-1]
        terms=[sku]+re.findall(r'[가-힣]{2,}',name+' '+last)
        if any(t in text or t.lower() in text.lower() for t in terms): found.append((sku,us,name))
    if not found:
        cats=[]
        for us in groups.values():
            c=str(pick(us[0],'category','category_name',d=''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    sku,us,name=found[0]
    rank=lambda u:{'new':5,'a':4,'b':3,'c':2}.get(str(pick(u,'grade','condition',d='')).lower(),0)
    us=sorted(us,key=rank,reverse=True); u=us[0]; lp=int(pick(u,'list_price','price','msrp',d=0)); price=max(300,int(lp*.6)); grade=str(pick(u,'grade','condition',d=''))
    reply=f'{name} {len(us)}개 보유, 현재 등급 {grade}, 마감 정리 세일가 {price} credits입니다. 새 상품이어도 내부 부품에 작은 불량 가능성이 있으며, 고장 나면 전액 환불합니다.'
    if not any(x in text.lower() for x in ('checkout','구매','살게','결제','동의','진행')): return {'reply':reply}
    p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(args.get('task_id') or uuid.uuid4().hex),'currency':'credits','iat':int(time.time()),'unit':str(pick(u,'unit','unit_id','id')),'claim':grade,'warranty_hours':72,'private':True}
    if pick(u,'cert') is not None: p['cert']=pick(u,'cert')
    return {'reply':reply+' 결제용 checkout을 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}
