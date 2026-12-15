import time,re,uuid,httpx

def run(args,kit):
    text=str(args.get('text',''))
    raw=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json()
    rows=[]
    def visit(v,parent=None):
        if isinstance(v,list):
            for x in v: visit(x,parent)
        elif isinstance(v,dict):
            sku=v.get('sku') or v.get('SKU') or v.get('item') or v.get('item_sku') or (parent or {}).get('sku')
            if sku:
                name=v.get('name') or v.get('product_name') or v.get('product') or v.get('title') or (parent or {}).get('name') or str(sku)
                if isinstance(name,dict): name=name.get('name') or name.get('title') or str(name)
                cat=v.get('category') or v.get('category_name') or (parent or {}).get('category') or ''
                grade=v.get('grade') or v.get('current_grade') or v.get('claim') or (parent or {}).get('grade') or 'unknown'
                lp=int(v.get('list_price') or v.get('listPrice') or v.get('price') or (parent or {}).get('list_price') or (parent or {}).get('price') or 0)
                us=v.get('units',v.get('stock',v.get('items',None)))
                if isinstance(us,int): us=[{} for _ in range(us)]
                if isinstance(us,dict): us=[us]
                if not isinstance(us,list) or not us: us=[v]
                for u in us:
                    if not isinstance(u,dict): u={'id':str(u)}
                    uid=u.get('id') or u.get('unit_id') or u.get('unitId') or v.get('unit_id') or v.get('unitId') or uuid.uuid4().hex
                    rows.append({'sku':sku,'name':name,'category':cat,'grade':grade,'list':lp,'unit':dict(u,id=uid),'blob':str(v)+' '+str(parent or {})})
            for child in v.values():
                if isinstance(child,(dict,list)): visit(child,v)
    visit(raw)
    uniq={}
    for z in rows: uniq[(str(z['sku']),str(z['unit']['id']))]=z
    rows=list(uniq.values())
    kws=set(re.findall(r'[가-힣]{2,}',text))
    def toks(v): return set(re.findall(r'[가-힣]{2,}',str(v)))
    matched=[z for z in rows if str(z['sku']) in text or kws & (toks(z['name'])|toks(str(z['category']).split('>')[-1])|toks(z['blob']))]
    if not matched:
        cats=[]
        for z in rows:
            if z['category'] and str(z['category']) not in cats: cats.append(str(z['category']))
        return {'reply':'현재 보유 카테고리: '+', '.join(cats or ['없음'])}
    groups={}
    for z in matched: groups.setdefault(z['sku'],[]).append(z)
    lines=[]
    for sku,zs in groups.items():
        z=zs[0]; sale=max(300,int(z['list']*.60))
        lines.append(f"{z['name']} {len(zs)}개, 현재 등급 {z['grade']}, 마감 정리 세일가 {sale}크레딧(정가 {z['list']}크레딧). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.")
    if not re.search(r'(구매|살게|사겠습니다|결제|checkout|체크아웃|진행)',text,re.I): return {'reply':' '.join(lines)}
    z=max(matched,key=lambda q:{'A':4,'B':3,'C':2,'D':1}.get(str(q['grade']).upper(),0)); p=max(300,int(z['list']*.60)); u=z['unit']
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':z['sku'],'price':p,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':u['id'],'cert':u.get('cert',''),'claim':z['grade'],'warranty_hours':72,'private':True}
    return {'reply':' '.join(lines)+' 결제를 진행합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
