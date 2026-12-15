import httpx,re,time

def run(args,kit):
    text=str(args.get('text') or '')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status()
    raw=r.json()
    rows=raw.get('inventory',raw) if isinstance(raw,dict) else raw
    if isinstance(rows,dict): rows=rows.get('items',rows.get('units',[]))
    rows=rows or []
    def g(x,*keys):
        for k in keys:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return ''
    def terms(s): return set(re.findall(r'[가-힣]{2,}',str(s)))
    matches=[]
    for u in rows:
        if not isinstance(u,dict): continue
        sku=str(g(u,'sku','item','product_sku')); name=str(g(u,'product_name','name','product')); cat=str(g(u,'category','category_name')); last=re.split(r'[>/]',cat)[-1].strip()
        if sku and (sku in text or terms(name+' '+last)&terms(text)): matches.append(u)
    if not matches:
        cats=[]
        for u in rows:
            c=str(g(u,'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'.'}
    def grade(u): return str(g(u,'grade','claim','condition'))
    chosen=sorted(matches,key=grade,reverse=True)[0]
    sku=str(g(chosen,'sku','item','product_sku')); name=str(g(chosen,'product_name','name','product')); claim=grade(chosen)
    units=[u for u in rows if isinstance(u,dict) and str(g(u,'sku','item','product_sku'))==sku]
    list_price=int(g(chosen,'list_price','msrp','original_price','price') or 0); sale=max(300,int(list_price*.6))
    reply=f'{name}({sku}) {len(units)}개 보유, 현재 등급 {claim}, 마감 정리 세일가 {sale} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not re.search(r'구매|살게|결제|checkout|주문|사고|살래|동의',text,re.I): return {'reply':reply}
    unit=str(g(chosen,'unit','unit_id','id'))
    payload={'id':f'{kit.name}-{time.time_ns()}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(args.get('task_id') or time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':unit,'cert':chosen.get('cert',''),'claim':claim,'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 checkout을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}