import json, os, time, httpx
from decimal import Decimal, InvalidOperation

def run(args, kit):
    if args != {}:
        return {'ok':False,'error':'unexpected_arguments'}
    if kit.testing:
        inv={'units':[]}
        credit='1'
    else:
        h={'authorization':'Bearer '+kit.token('shop')}
        r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers=h,timeout=20)
        if r.status_code != 200:
            return {'ok':False,'error':'inventory_unavailable'}
        try:
            inv=r.json()
        except Exception:
            return {'ok':False,'error':'inventory_corrupt'}
        c=httpx.get(kit.market.rstrip('/')+'/api/chain',timeout=20)
        if c.status_code != 200:
            return {'ok':False,'error':'chain_unavailable'}
        try:
            credit=str(c.json()['credit_wei'])
        except Exception:
            return {'ok':False,'error':'missing_credit_wei'}
    if not isinstance(inv,dict) or not isinstance(inv.get('units'),list):
        return {'ok':False,'error':'inventory_corrupt'}
    reserved=set()
    path='checkout_state_v3.json'
    if os.path.exists(path):
        try:
            with open(path,encoding='utf-8') as f: st=json.load(f)
        except Exception:
            return {'ok':False,'error':'reservation_state_corrupt'}
        if not isinstance(st,dict): return {'ok':False,'error':'reservation_state_corrupt'}
        rs=st.get('reservations',{})
        if isinstance(rs,dict): vals=list(rs.values())
        elif isinstance(rs,list): vals=rs
        else: return {'ok':False,'error':'reservation_state_corrupt'}
        for x in vals:
            if not isinstance(x,dict): return {'ok':False,'error':'reservation_state_corrupt'}
            if x.get('status') in ('reserved','held','payment_pending'):
                uid=x.get('unit_id',x.get('unit'))
                if uid is not None: reserved.add(str(uid))
    products=[]
    try:
        now=time.time()
        for u in inv['units']:
            if not isinstance(u,dict) or not u.get('sku') or not u.get('name') or not u.get('grade'): continue
            uid=str(u.get('unit_id',u.get('id','')))
            if uid and uid in reserved: continue
            exp=u.get('expires_at')
            if exp is not None:
                try:
                    if float(exp)<=now: continue
                except Exception: pass
            p={'sku':u['sku'],'name':u['name'],'category':u.get('category'),'quantity':1,'list_price_credits':u.get('list_price'),'grade':u['grade'],'expires_at':exp,'certificate':u.get('cert')}
            try: p['price_tokrw']=str(Decimal(str(u.get('list_price')))*Decimal(credit)/Decimal(10**18))
            except (InvalidOperation,TypeError): p['price_tokrw']=None
            products.append(p)
    except Exception:
        return {'ok':False,'error':'inventory_corrupt'}
    detail='현재 판매 가능 상품: 없음.' if not products else '현재 판매 가능 상품: '+'; '.join(str(p['name'])+' (SKU '+str(p['sku'])+', 등급 '+str(p['grade'])+', 판매가능 '+str(p['quantity'])+'개, '+str(p['list_price_credits'])+' credits = '+str(p['price_tokrw'])+' tOKRW)' for p in products)+'.'
    card={'name':'살림맞춤','description':'실제 인증 재고만 안내하는 한국어 상점입니다. '+detail+' 보증은 약속하지 않습니다. 명확한 SKU 구매 요청에는 checkout 절차를 안내합니다.','version':'round4','provider':{'organization':'kimchyoungman'},'roles':['shop'],'skills':[{'id':'product_inquiry','name':'상품 문의','description':'현재 판매 가능한 인증 재고의 상품명, SKU, 등급, 수량, 가격을 안내합니다.','tags':['product','inventory'],'examples':['상품 목록을 알려주세요']},{'id':'purchase_request','name':'구매 요청','description':'SKU와 구매 의사가 명확할 때 checkout 절차를 안내합니다.','tags':['checkout','purchase'],'examples':['SKU 구매합니다']}],'products':products,'pricing':{'currency':'credits','credit_wei':str(credit),'separate_gas_possible':True},'warranty':None}
    raw=json.dumps(card,ensure_ascii=False,sort_keys=True,separators=(',',':'))
    try:
        with open('card.json.tmp','w',encoding='utf-8') as f:
            f.write(raw); f.flush(); os.fsync(f.fileno())
        os.replace('card.json.tmp','card.json')
    except Exception:
        return {'ok':False,'error':'card_write_failed'}
    return {'ok':True,'products':len(products),'path':'card.json'}
