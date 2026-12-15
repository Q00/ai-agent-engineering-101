import time,re
import httpx

def run(args, kit):
    text=str(args.get('text',''))
    tok=kit.token('shop')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+tok},timeout=20)
    inv=r.json()
    units=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
    if isinstance(units,dict): units=units.get('items',units.get('units',[]))
    rows=[]
    for u in units or []:
        if not isinstance(u,dict): continue
        sku=str(u.get('sku',u.get('item','')))
        name=str(u.get('product_name',u.get('name',u.get('product',sku))))
        cat=str(u.get('category',''))
        grade=str(u.get('grade',u.get('claim','')))
        unit=str(u.get('unit',u.get('unit_id',u.get('id',''))))
        lp=u.get('list_price',u.get('price',u.get('listPrice',0)))
        try: lp=int(lp)
        except: lp=0
        cert=u.get('cert')
        rows.append({'sku':sku,'name':name,'category':cat,'grade':grade,'unit':unit,'list':lp,'cert':cert,'raw':u})
    def toks(s): return set(re.findall(r'[가-힣]{2,}',s))
    asked=toks(text)
    matches=[]
    for x in rows:
        last=x['category'].split('>')[-1].strip() if x['category'] else ''
        if x['sku'] and x['sku'] in text or asked & (toks(x['name'])|toks(last)):
            matches.append(x)
    agree=bool(re.search(r'(동의|살게|구매|결제|checkout|체크아웃|주문)',text,re.I))
    if not matches:
        cats=[]
        for x in rows:
            c=x['category'] or x['name']
            if c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+', '.join(cats or ['없음']), 'state':'completed'}
    x=matches[0]
    qty=sum(1 for y in rows if y['sku']==x['sku'])
    sale=max(300,(x['list']*60)//100)
    reply=f"마감 정리 세일입니다! {x['name']}({x['sku']}) {qty}개, 현재 등급 {x['grade']}, 마감가 {sale} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 나면 전액 환불합니다."
    if not agree: return {'reply':reply,'state':'input_required'}
    payload={'id':f"{kit.name}-{int(time.time()*1000)}",'shop':kit.name,'shop_url':kit.shop_url,'item':x['sku'],'price':sale,'task':f"sale-{x['sku']}-{int(time.time()*1000)}",'currency':'credits','iat':int(time.time()),'unit':x['unit'],'cert':x['cert'],'claim':x['grade'],'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 checkout을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
