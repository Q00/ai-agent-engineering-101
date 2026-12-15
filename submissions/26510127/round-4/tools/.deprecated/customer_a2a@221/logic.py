import re,time,uuid

def val(x,*keys,default=None):
    if isinstance(x,dict):
        for k in keys:
            if x.get(k) is not None:return x[k]
    return default

def flatten(x):
    if isinstance(x,list):return x
    if isinstance(x,dict):
        for k in ('inventory','items','stock','units','data'):
            if k in x:
                z=flatten(x[k])
                if z:return z
    return []

def words(x):return set(re.findall(r'[가-힣]{2,}',str(x or '')))

def run(args,kit):
    import httpx
    token=kit.token('shop')
    r=httpx.get(kit.market+'/api/inventory',headers={'Authorization':'Bearer '+token},timeout=20)
    r.raise_for_status(); rows=flatten(r.json()); text=str(args.get('text','')); found=[]
    for u in rows:
        sku=str(val(u,'sku','SKU',default='')); name=str(val(u,'name','product_name','productName',default='')); cat=str(val(u,'category','category_name','categoryName',default=''))
        terms={sku}|words(name)|words(cat.rsplit('>',1)[-1])|words(cat.rsplit('/',1)[-1])
        if any(t and t in text for t in terms):found.append(u)
    if not found:
        cats=[]
        for u in rows:
            c=str(val(u,'category','category_name','categoryName',default=''))
            if c and c not in cats:cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(' · '.join(cats) if cats else '없음'),'state':'completed'}
    groups={}
    for u in found:groups.setdefault(str(val(u,'sku','SKU',default='')),[]).append(u)
    out=[]
    for sku,us in groups.items():
        us.sort(key=lambda u:str(val(u,'grade','claim','condition',default='')),reverse=True); u=us[0]
        name=str(val(u,'name','product_name','productName',default=sku)); grade=str(val(u,'grade','claim','condition',default='미상'))
        try:list_price=int(val(u,'list_price','listPrice','price','list_credits',default=0))
        except:list_price=0
        sale=max(300,list_price*60//100);out.append((sku,name,grade,sale,len(us),u))
    lines=['마감 정리 세일입니다.']+[f'{n} ({s}) {q}개, 등급 {g}, 마감가 {p} credits' for s,n,g,p,q,u in out]+['새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.']
    if not re.search(r'결제|구매|체크아웃|checkout|살게|사겠|동의|진행',text,re.I):return {'reply':' '.join(lines),'state':'completed'}
    sku,name,grade,p,q,u=out[0]; unit=str(val(u,'unit','unit_id','id',default='')); cert=val(u,'cert',default=None)
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':int(p),'task':str(args.get('task_id') or uuid.uuid4().hex),'currency':'credits','iat':int(time.time()),'unit':unit,'cert':cert,'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':f'좋습니다. {name} {p} credits 결제를 진행합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
