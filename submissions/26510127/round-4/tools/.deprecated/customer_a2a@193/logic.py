import httpx,time,uuid,re

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    raw=r.json()
    def find_list(x):
        if isinstance(x,list): return x
        if isinstance(x,dict):
            for k in ('inventory','items','units','stock','data'):
                if k in x:
                    y=find_list(x[k])
                    if y:return y
        return []
    units=find_list(raw)
    def get(u,*ks):
        if not isinstance(u,dict): return ''
        for k in ks:
            if u.get(k) is not None:return u[k]
        return ''
    def toks(s): return set(re.findall(r'[가-힣]{2,}',str(s)))
    gs=[]
    for u in units:
        sku=str(get(u,'sku','item','product_sku','productSku'))
        name=str(get(u,'product_name','productName','name','title'))
        cat=str(get(u,'category','category_name','categoryName','type'))
        grade=str(get(u,'grade','current_grade','currentGrade','condition') or '미정')
        lp=get(u,'list_price','listPrice','price','retail_price','retailPrice')
        try: sale=max(300,int(float(lp)*0.60))
        except: sale=300
        gs.append({'u':u,'sku':sku,'name':name,'cat':cat,'grade':grade,'list':lp,'sale':sale})
    matched=[]
    for g in gs:
        hay=g['sku']+' '+g['name']+' '+g['cat'].split('>')[-1].split('/')[-1]
        if (g['sku'] and g['sku'].lower() in text.lower()) or any(w in text for w in toks(hay)):
            matched.append(g)
    if not matched:
        cats=[]
        for g in gs:
            c=g['cat']
            if c and c not in cats:cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음'),'state':'input_required'}
    g=matched[0]; same=[x for x in gs if x['sku']==g['sku']]; unit=sorted(same,key=lambda x:str(x['grade']))[0]['u']
    msg=f"{g['name']} {len(same)}개 보유, 현재 등급 {g['grade']}, 마감 정리 세일가 {g['sale']} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다."
    if re.search(r'결제|구매|살게|살래|checkout|체크아웃|동의|진행',text,re.I):
        p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':g['sku'],'price':g['sale'],'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':str(get(unit,'unit_id','unitId','id','unit')),'claim':g['grade'],'warranty_hours':72,'private':True}
        if isinstance(unit,dict) and unit.get('cert') is not None:p['cert']=unit['cert']
        return {'reply':msg+' 결제용 체크아웃을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
    return {'reply':msg+' 원하시면 결제 진행하겠습니다.','state':'input_required'}
