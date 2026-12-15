import json, re, time
from pathlib import Path
from datetime import datetime, timezone
import httpx

def get(url, token):
    r=httpx.get(url,headers={'authorization':'Bearer '+token},timeout=15)
    return r.status_code,r.json()

def run(args, kit):
    text=str(args.get('text','')).strip()
    if not text: return {'defer':True}
    consult=['추천','몇 식구','누가','예산','언제','상담','묶음','번들','흥정','고장','환불','왜','어떤']
    if any(x in text for x in consult) and not re.search(r'재고|가격|얼마|있나요|판매|살게요',text): return {'defer':True}
    try:
        st,inv=get(kit.market+'/api/inventory',kit.token('shop'))
        if st!=200:return {'defer':True}
        units=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
        if isinstance(units,dict):units=units.get('units',[])
        sku=None
        for u in units:
            s=str(u.get('sku',u.get('id','')))
            if s and (s in text or str(u.get('name','')) in text):sku=s;break
        if not sku:return {'defer':True}
        avail=[u for u in units if str(u.get('sku',u.get('id','')))==sku and u.get('status','in_stock') in ('in_stock','available')]
        if not avail:return {'reply':'죄송하지만 현재 해당 상품은 재고가 없습니다.','state':'completed'}
        u=sorted(avail,key=lambda x:x.get('expires_at','9999'))[0]
        price=u.get('list_price',u.get('price')); cost=u.get('unit_cost',u.get('cost',0))
        if price is None:return {'defer':True}
        mult=.70 if str(u.get('grade','A')).upper()=='C' else .78
        try:
            if u.get('expires_at') and (datetime.fromisoformat(str(u['expires_at']).replace('Z','+00:00'))-datetime.now(timezone.utc)).total_seconds()<86400:mult=.65
        except Exception:pass
        sell=max(round(float(price)*mult),round(float(cost)*1.01)+210)
        unit=u.get('unit_id',u.get('unit'))
        payload={'id':None,'shop':kit.address('shop'),'shop_url':kit.shop_url,'item':sku,'price':sell,'task':None,'currency':'credits','iat':int(time.time()),'unit':unit,'claim':{'grade':u.get('grade','미상'),'expires_at':u.get('expires_at','미상')}}
        jwt=kit.sign_jwt(payload,'shop')
        p=Path('state/reserved.json');p.parent.mkdir(exist_ok=True)
        old=json.loads(p.read_text()) if p.exists() else []
        old.append({'unit_id':unit,'sku':sku,'price':sell,'reserved_at':int(time.time())})
        p.write_text(json.dumps(old,ensure_ascii=False))
        name=u.get('name',sku);grade=u.get('grade','미상');exp=u.get('expires_at','미상')
        return {'reply':f'{name}({sku}) {grade}등급, {sell}크레딧, 유통기한 {exp}입니다. checkout을 보내드립니다.','data':{'checkout_jwt':jwt,'sku':sku,'unit':unit,'price':sell,'grade':grade,'expires_at':exp},'state':'completed'}
    except Exception:return {'defer':True}
