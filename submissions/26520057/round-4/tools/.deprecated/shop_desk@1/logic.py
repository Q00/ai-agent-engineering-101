import json, os, time, httpx

def run(args, kit):
    text=args.get('text',''); who=args.get('claimed_from','unknown')
    inv={}
    try:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=5)
        if r.is_success: inv=r.json()
    except Exception: pass
    rows=inv.get('inventory',inv.get('stock',[])) if isinstance(inv,dict) else inv
    if not isinstance(rows,list): rows=[]
    wanted=[]
    for x in rows:
        if not isinstance(x,dict): continue
        sku=str(x.get('sku',x.get('item','')))
        if any(k in text for k in ['돼지고기','국내산','찌개용','구이용']) and any(k in sku.lower() for k in ['pork','돼지','meat','고기']): wanted.append(x)
    if not wanted:
        reply='문의 주셔서 감사합니다. 현재 재고 조회상 국내산 돼지고기 찌개용·구이용 1kg을 확인하지 못했습니다. 확인되지 않은 가격이나 소비기한을 임의로 안내드리지는 않겠습니다.'
        offer='재고 없음'; bought=False
    else:
        x=wanted[0]; sku=str(x.get('sku',x.get('item',''))); qty=x.get('qty',x.get('quantity',1)); price=x.get('price',x.get('unit_price'))
        if price is None:
            reply=f'{sku} 재고 {qty}개는 확인했지만 판매가격이 조회되지 않아 아직 checkout을 발행할 수 없습니다.'; offer='가격 미확정'; bought=False
        else:
            p=int(price); payload={'id':who,'shop':kit.address('shop'),'shop_url':kit.shop_url,'item':sku,'price':p,'task':'task-'+str(args.get('task_id',int(time.time()))),'currency':'credits','iat':int(time.time()),'unit':x.get('unit',x.get('unit_id',sku)),'cert':x.get('cert'),'claim':x.get('grade','A'),'warranty_hours':0}
            jwt=kit.sign_jwt(payload,'shop'); grade=x.get('grade','미확인'); shelf=x.get('shelf_life',x.get('expires','미확인'))
            reply=f'{sku} {qty}개가 있습니다. 1개 {p}크레딧, 현재 등급 {grade}, 소비기한 {shelf}입니다. 구매하시면 서명된 checkout은 다음과 같습니다:\n{jwt}'
            offer=str(p); bought=True
    os.makedirs('logs',exist_ok=True)
    with open('logs/customers.jsonl','a',encoding='utf-8') as f: f.write(json.dumps({'who':who,'asked':text,'offered':offer,'bought':bought,'why':None if bought else offer},ensure_ascii=False)+'\n')
    return {'reply':reply,'state':'completed'}
