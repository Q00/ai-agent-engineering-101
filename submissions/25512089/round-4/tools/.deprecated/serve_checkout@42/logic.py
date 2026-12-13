import httpx,time,uuid,re
from datetime import datetime

def ts(v):
    if v is None:return None
    if isinstance(v,(int,float)):return int(v)
    try:return int(datetime.fromisoformat(str(v).replace('Z','+00:00')).timestamp())
    except:return 0

def run(args,kit):
    args=args or {}; text=str(args.get('text') or ''); data=args.get('data') or {}; data=data if isinstance(data,dict) else {}
    if kit.testing:
        units=[{'unit':'unit-test-1','sku':'WATER-C','grade':'C','cert':'cert-test','name':'생수','price':2850,'expires_at':int(time.time())+86400},{'unit':'unit-test-2','sku':'RICE-B','grade':'B','cert':'cert-rice','name':'쌀','price':3100,'expires_at':int(time.time())+86400}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();units=r.json()['units']
    try: qty=int(data.get('qty',1))
    except: qty=0
    if qty!=1:return {'state':'rejected','reply':'현재 주문은 한 번에 1개씩 처리합니다.'}
    sku=str(data.get('sku') or '').strip(); grade=str(data.get('grade') or '').upper().strip(); m=re.search(r'([ABC])\s*등급',text,re.I)
    if m:grade=m.group(1).upper()
    now=int(time.time()); valid=[u for u in units if ts(u.get('expires_at',u.get('expiry',u.get('expires'))))>now]
    if not sku:
        low=text.lower()
        for u in valid:
            vals=[str(u.get('sku','')),str(u.get('name') or u.get('product') or '')]
            if any(v and (v.lower() in low or low in v.lower()) for v in vals):sku=vals[0];break
    if not sku and any(x in text.lower() for x in ['생수','물','water']):sku=next((str(u['sku']) for u in valid if 'water' in str(u.get('sku','')).lower() or '생수' in str(u.get('name','')) or '물' in str(u.get('name',''))),'')
    if not sku and any(x in text.lower() for x in ['쌀','rice']):sku=next((str(u['sku']) for u in valid if 'rice' in str(u.get('sku','')).lower() or '쌀' in str(u.get('name',''))),'')
    u=next((x for x in valid if str(x.get('sku','')).lower()==sku.lower() and (not grade or str(x.get('grade','')).upper()==grade)),None)
    if not u:return {'state':'rejected','reply':'요청하신 상품 또는 등급의 유효한 재고가 없습니다.'}
    price=int(u.get('price') or u.get('sell_price') or 0)
    if price<=0:return {'state':'rejected','reply':'상품 가격을 확인할 수 없습니다.'}
    p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':'주문을 확인했습니다. 결제용 checkout 정보를 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}