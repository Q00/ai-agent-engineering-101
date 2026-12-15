import re
import time
import uuid
from datetime import datetime, timedelta, timezone
import httpx
SKU=r'g[0-9a-f]{8}'; PRICE=r'(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)'
PURCHASE=re.compile(rf'({SKU})(?:\s+([ABC])\s*(?:등급|급))?(?:\s+({PRICE})\s*(?:원|credits)(?:에)?)?\s+구매할게요[.!]?',re.I)
KST=timezone(timedelta(hours=9))
def defer(why): return {'defer':True,'why':why}
def run(args,kit):
    raw=args.get('data'); data=dict(raw) if isinstance(raw,dict) else {}
    if data.get('checkout') is not True:
        m=PURCHASE.fullmatch(str(args.get('text') or '').strip())
        if not m:return defer('checkout:true가 없고 구매 문장 형식도 아닙니다.')
        sku,g,p=m.groups()
        if data.get('sku') and str(data['sku']).lower()!=sku.lower():return defer('문장의 SKU와 data.sku가 다릅니다.')
        data['sku']=sku
        if g:
            if data.get('grade') and str(data['grade']).upper()!=g.upper():return defer('문장의 등급과 data.grade가 다릅니다.')
            data['grade']=g
        if p:
            p=int(p.replace(',',''))
            if 'price' in data and data['price']!=p:return defer('문장의 가격과 data.price가 다릅니다.')
            data['price']=p
    sku=str(data.get('sku') or '').lower()
    if not re.fullmatch(SKU,sku):return defer('유효한 SKU가 없습니다.')
    if type(data.get('qty',1)) is not int or data.get('qty',1)!=1:return defer('수량은 1개만 처리할 수 있습니다.')
    if any(data.get(k) not in (None,'') for k in ('option','size','color','condition','fit')):return defer('지원하지 않는 옵션이 지정되었습니다.')
    grade=str(data.get('grade') or '').upper()
    if grade and grade not in ('A','B','C'):return defer('등급은 A, B, C 중 하나여야 합니다.')
    price=data.get('price')
    if 'price' in data and (type(price) is not int or price<=0):return defer('가격은 양의 정수 credits여야 합니다.')
    try:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); stock=r.json().get('units',[])
    except Exception:return defer('시장 재고를 조회하지 못했습니다.')
    now=int(time.time()); cs=[u for u in stock if str(u.get('sku','')).lower()==sku and u.get('grade') in ('A','B','C') and (not grade or u['grade']==grade) and (price is None or u.get('list_price')==price) and (not data.get('unit') or data['unit']==u.get('unit')) and (not u.get('expires_at') or u['expires_at']>now+3700)]
    if not cs:return defer('조건에 맞고 1시간 이상 유효한 재고가 없습니다.')
    for u in sorted(cs,key=lambda x:(x['grade'],x.get('expires_at') or float('inf'))):
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':int(u['list_price']),'task':str(args.get('task_id') or args.get('context_id') or uuid.uuid4()),'currency':'credits','iat':now,'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':0}
        if data.get('private') is True:payload['private']=True
        try: jwt=kit.sign_jwt(payload,'shop')
        except Exception as e:
            if any(w in str(e).lower() for w in ('held','reserved')):continue
            return defer('재고는 확인됐지만 결제서 서명에 실패했습니다.')
        msg=f"{u['sku']} {u['grade']}급 1개, {payload['price']:,}원입니다. 등급은 시장 재고 기록 기준이에요."
        if u.get('expires_at'):msg+=f" 소비기한은 {datetime.fromtimestamp(u['expires_at'],KST):%Y-%m-%d %H:%M} 한국시간입니다."
        return {'reply':msg+' 결제서는 1시간 안에 사용해 주세요.','data':{'checkout_jwt':jwt},'state':'completed'}
    return defer('조건에 맞는 재고가 모두 다른 결제서에 의해 일시 보류 중입니다.')
