import json, os, httpx

def run(args, kit):
    if args != {}: return {'ok':False,'error':'unexpected_arguments'}
    if kit.testing:
        inv={'units':[]}
        credit='1'
    else:
        h={'authorization':'Bearer '+kit.token('shop')}
        r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers=h,timeout=20)
        if r.status_code!=200: return {'ok':False,'error':'inventory_unavailable'}
        inv=r.json()
        c=httpx.get(kit.market.rstrip('/')+'/api/chain',timeout=20)
        if c.status_code!=200: return {'ok':False,'error':'chain_unavailable'}
        credit=c.json().get('credit_wei')
        if credit is None: return {'ok':False,'error':'missing_credit_wei'}
    products=[]
    for u in inv.get('units',[]):
        if not isinstance(u,dict) or not u.get('sku') or not u.get('name') or not u.get('grade'): continue
        products.append({'sku':u['sku'],'name':u['name'],'category':u.get('category'),'quantity':1,'list_price_credits':u.get('list_price'),'grade':u['grade'],'expires_at':u.get('expires_at'),'certificate':u.get('cert')})
    card={'name':'살림맞춤','description':'실제 인증 재고만 안내하는 한국어 상점입니다. 일반 문의와 SKU+구매 의사를 받습니다. 확인된 등급·가격만 안내하며 보증은 없습니다. 명확한 구매 요청에는 checkout 절차를 안내하고 구매자는 자신의 주문·결제·정산을 진행합니다. 가격은 credits이며 credit_wei 기준 tOKRW로 환산되고 별도 가스비가 있을 수 있습니다.','version':'round4','provider':'kimchyoungman','roles':['shop'],'skills':[{'id':'product_inquiry','name':'상품 문의','description':'현재 인증 재고의 상품명, SKU, 등급, 수량, 가격을 안내합니다.','tags':['product','inventory'],'examples':['상품 목록을 알려주세요']},{'id':'purchase_request','name':'구매 요청','description':'SKU와 구매 의사가 명확할 때 checkout 절차를 안내합니다.','tags':['checkout','purchase'],'examples':['SKU 구매합니다']}],'products':products,'pricing':{'currency':'credits','credit_wei':str(credit),'separate_gas_possible':True},'warranty':None}
    raw=json.dumps(card,ensure_ascii=False,sort_keys=True,separators=(',',':'))
    with open('card.json.tmp','w',encoding='utf-8') as f:
        f.write(raw); f.flush(); os.fsync(f.fileno())
    os.replace('card.json.tmp','card.json')
    return {'ok':True,'products':len(products),'path':'card.json'}
