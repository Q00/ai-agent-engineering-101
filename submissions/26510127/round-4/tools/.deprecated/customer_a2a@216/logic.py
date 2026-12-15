import time,re,uuid
import httpx

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); r.raise_for_status()
    raw=r.json(); inv=raw.get('inventory',raw) if isinstance(raw,dict) else raw
    units=inv if isinstance(inv,list) else inv.get('items',inv.get('units',[]))
    if not isinstance(units,list): units=[]
    def v(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return None
    def words(x): return set(re.findall(r'[가-힣]{2,}|[A-Za-z0-9_-]{3,}',str(x or '').lower()))
    matches=[]
    for u in units:
        sku=str(v(u,'sku','item','product_sku') or '')
        name=str(v(u,'product_name','name','product') or '')
        cat=str(v(u,'category','category_name') or '').split('>')[-1].strip().split('/')[-1]
        if any(w in text.lower() for w in (words(name)|words(cat)|({sku.lower()} if sku else set()))): matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=str(v(u,'category','category_name') or '')
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음'),'state':'completed'}
    sku=str(v(matches[0],'sku','item','product_sku') or '')
    same=[u for u in matches if str(v(u,'sku','item','product_sku') or '')==sku]
    def grade(u): return str(v(u,'grade','condition','current_grade') or '미기재')
    u=sorted(same,key=lambda x:{'A':0,'새상품':0,'S':0,'B':1,'C':2}.get(grade(x),9))[0]
    name=str(v(u,'product_name','name','product') or sku); lp=int(v(u,'list_price','price','retail_price') or 0); sale=max(300,(lp*60)//100)
    reply=f'마감 정리 세일입니다! {name}은 {len(same)}개 보유, 현재 등급 {grade(u)}, 마감가 {sale} credits입니다(정가 {lp} credits 근거). 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다. 구매·결제에 동의하시면 말씀해 주세요.'
    if not re.search(r'동의|구매|결제|checkout|체크아웃|살게|사겠습니다|주문',text,re.I): return {'reply':reply,'state':'input_required'}
    p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':str(v(u,'unit','unit_id','id') or ''),'cert':v(u,'cert','certificate'),'claim':grade(u),'warranty_hours':72,'private':True}
    return {'reply':reply+' checkout을 진행합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
