import json, re, time, hashlib
import httpx

def _get(url, token=None):
    h={}
    if token: h['authorization']='Bearer '+token
    r=httpx.get(url,headers=h,timeout=15)
    return r.status_code, r.json()

def run(args, kit):
    text=str(args.get('text','')).strip()
    if not text:
        return {'defer':True}
    low=text.lower()
    consult=['추천','몇 식구','누가','예산','언제','상담','묶음','번들','흥정','고장','환불','왜','어떤']
    if any(x in text for x in consult) and not re.search(r'재고|가격|얼마|있나요|판매',text):
        return {'defer':True}
    try:
        st, inv=_get(kit.market+'/api/inventory', 'Bearer '+kit.token('shop'))
        if st != 200: return {'defer':True}
        units=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
        if isinstance(units,dict): units=units.get('units',[])
        sku=None
        for u in units:
            s=str(u.get('sku',u.get('id','')))
            if s and (s in text or u.get('name','') in text): sku=s; break
        if not sku:
            return {'defer':True}
        avail=[u for u in units if str(u.get('sku',u.get('id','')))==sku and u.get('status','in_stock') in ('in_stock','available')]
        if not avail:
            return {'reply':'죄송하지만 현재 해당 상품은 재고가 없습니다.','state':'completed'}
        u=sorted(avail,key=lambda x:x.get('expires_at','9999'))[0]
        price=u.get('list_price',u.get('price'))
        if price is None:
            return {'defer':True}
        mult=0.70 if str(u.get('grade','A')).upper()=='C' else 0.78
        if u.get('expires_at'):
            try:
                from datetime import datetime,timezone
                dt=datetime.fromisoformat(str(u['expires_at']).replace('Z','+00:00'))
                if (dt-datetime.now(timezone.utc)).total_seconds()<86400: mult=0.65
            except Exception: pass
        sell=round(float(price)*mult)
        cost=u.get('unit_cost',u.get('cost',0))
        sell=max(sell,round(float(cost)*1.01)+210)
        name=u.get('name',sku); grade=u.get('grade','미상'); exp=u.get('expires_at','미상')
        reply=f'{name}({sku}) {grade}등급, 판매가 {sell}크레딧, 유통기한 {exp}입니다. 필요하시면 이 단위로 checkout을 안내하겠습니다.'
        return {'reply':reply,'data':{'sku':sku,'unit':u.get('unit_id',u.get('unit')), 'price':sell,'grade':grade,'expires_at':exp},'state':'completed'}
    except Exception:
        return {'defer':True}
