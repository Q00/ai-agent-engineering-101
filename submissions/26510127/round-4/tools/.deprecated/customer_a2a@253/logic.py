import base64, json, re, time, uuid
import httpx

def _words(s): return set(re.findall(r'[가-힣]{2,}', str(s or '')))
def _field(x,*ks,d=None):
    for k in ks:
        if k in x and x[k] is not None:return x[k]
    return d

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10); r.raise_for_status()
    raw=r.json(); items=raw.get('inventory',raw.get('items',raw if isinstance(raw,list) else []))
    matches=[]
    for it in items:
        sku=str(_field(it,'sku','item','id',d='')); name=str(_field(it,'product_name','name','product',d='')); cat=str(_field(it,'category','category_name',d=''))
        ws=_words(name)|_words(cat.rsplit('>',1)[-1])|_words(cat.rsplit('/',1)[-1])
        if (sku and sku.lower() in text.lower()) or any(w in text for w in ws): matches.append(it)
    if not matches:
        cats=[]
        for it in items:
            c=str(_field(it,'category','category_name',d=''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' / '.join(cats),'state':'completed'}
    it=sorted(matches,key=lambda x:{'A':0,'B':1,'C':2}.get(str(_field(x,'grade','claim',d='Z')),9))[0]
    sku=str(_field(it,'sku','item','id',d='')); name=str(_field(it,'product_name','name','product',d=sku)); units=_field(it,'units','stock_units','inventory',d=[])
    unit_obj=units[0] if isinstance(units,list) and units else {}; count=len(units) if isinstance(units,list) else int(_field(it,'quantity','qty','count',d=0)); grade=str(_field(it,'grade','claim',d=_field(unit_obj,'grade','claim',d='unknown'))); lp=int(_field(it,'list_price','price','retail_price',d=0)); sale=max(300,(lp*60)//100)
    reply=f'{name} {count}개 보유, 현재 등급 {grade}, 마감 정리 세일 가격 {sale} credits입니다. 신품이어도 내부 부품에 작은 결함 가능성이 있으며, 고장 시 판매가 전액 환불합니다.'
    if not re.search(r'(구매|결제|checkout|체크아웃|살게|사겠습니다|주문)',text,re.I): return {'reply':reply,'state':'completed'}
    uid=_field(unit_obj,'unit','unit_id','id',d=_field(it,'unit','unit_id',d=None))
    if not uid:return {'reply':reply+' 결제 가능한 재고 단위 확인이 필요합니다.','state':'input_required'}
    p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':uid,'cert':_field(unit_obj,'cert',d=_field(it,'cert',d=None)),'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':reply+' checkout을 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
