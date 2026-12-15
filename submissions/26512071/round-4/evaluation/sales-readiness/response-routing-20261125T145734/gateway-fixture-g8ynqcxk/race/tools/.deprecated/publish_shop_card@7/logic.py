import json, os, time, httpx
from decimal import Decimal, InvalidOperation

def run(args, kit):
    if args != {}: return {'ok':False,'error':'unexpected_arguments'}
    if kit.testing: return {'ok':False,'error':'fixture_only_no_live_io'}
    h={'authorization':'Bearer '+kit.token('shop')}
    try:
        r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers=h,timeout=20)
        c=httpx.get(kit.market.rstrip('/')+'/api/chain',timeout=20)
        if r.status_code!=200 or c.status_code!=200: return {'ok':False,'error':'snapshot_unavailable'}
        inv=r.json(); credit=str(c.json()['credit_wei'])
    except Exception: return {'ok':False,'error':'snapshot_corrupt'}
    if not isinstance(inv,dict) or not isinstance(inv.get('units'),list): return {'ok':False,'error':'inventory_corrupt'}
    products=[]; now=time.time()
    for u in inv['units']:
        if not isinstance(u,dict) or u.get('sku')!='G0026722f' or u.get('grade')!='A' or u.get('name') is None: continue
        try:
            if u.get('expires_at') is not None and float(u['expires_at'])<=now: continue
            price=int(u.get('list_price')); tok=str(Decimal(price)*Decimal(credit)/Decimal(10**18))
        except (ValueError,TypeError,InvalidOperation): return {'ok':False,'error':'inventory_corrupt'}
        products=[{'sku':u['sku'],'name':u['name'],'category':u.get('category'),'quantity':1,'list_price_credits':price,'price_tokrw':tok,'grade':'A','expires_at':u.get('expires_at'),'certificate':u.get('cert')}]; break
    detail='현재 판매 가능 상품: 없음.' if not products else '현재 판매 가능 상품: '+str(products[0]['name'])+' (SKU G0026722f, 등급 A, 4500 credits = '+products[0]['price_tokrw']+' tOKRW).'
    card={'name':'살림맞춤','description':'실제 인증 재고만 안내하는 한국어 상점입니다. '+detail+' 보증은 약속하지 않습니다. 결제에는 시장·가스 수수료가 발생할 수 있습니다.','version':'round4','provider':{'organization':'kimchyoungman'},'roles':['shop'],'products':products,'pricing':{'currency':'credits','credit_wei':credit,'possible_market_or_gas_fees':True},'warranty':None}
    try:
        with open('card.json.tmp','w',encoding='utf-8') as f:
            f.write(json.dumps(card,ensure_ascii=False,sort_keys=True,separators=(',',':'))); f.flush(); os.fsync(f.fileno())
        os.replace('card.json.tmp','card.json')
    except Exception: return {'ok':False,'error':'card_write_failed'}
    return {'ok':True,'products':len(products),'path':'card.json'}
