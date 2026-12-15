import json, re
import httpx

def _units(body):
    if isinstance(body, dict):
        u=body.get('units')
        if isinstance(u, list): return u
        if isinstance(u, dict): return [u]
        for k in ('inventory','items','stock'):
            if isinstance(body.get(k), list): return body[k]
    return []

def _accepted(text):
    return bool(re.search(r'(수락|구매할게|살게|주문할게|결제할게|진행해|확정)', text or ''))

def _complex(text):
    return bool(re.search(r'(예산|마감|등급|유통기한|여러|비교|할인|배송|조건|[0-9]+\s*개)', text or ''))

def run(args, kit):
    text=(args or {}).get('text','')
    if _accepted(text) or _complex(text):
        return {'defer':True}
    if kit.testing:
        body=getattr(kit,'test_inventory',{'units':[{'sku':'G3314c8d9','name':'G3314c8d9','grade':'B','quantity':1,'expiry':'미확인'}]})
    else:
        headers={'authorization':'Bearer '+kit.token('shop')}
        r=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=8)
        if r.status_code != 200:
            return {'reply':'현재 재고를 확인하지 못했습니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}
        body=r.json()
    units=_units(body)
    target=[]
    for x in units:
        if not isinstance(x,dict): continue
        sku=str(x.get('sku') or x.get('catalog') or x.get('id') or '')
        name=str(x.get('name') or x.get('catalog_name') or sku)
        if 'G3314c8d9'.lower() in (sku+' '+name).lower(): target.append(x)
    if not target: target=units
    lines=[]
    for x in target:
        sku=str(x.get('sku') or x.get('catalog') or x.get('id') or 'G3314c8d9')
        name=str(x.get('name') or x.get('catalog_name') or 'G3314c8d9')
        grade=x.get('grade') or x.get('quality') or '미확인'
        qty=x.get('quantity',x.get('units',x.get('available',0)))
        exp=x.get('expiry') or x.get('expires_at') or x.get('expiration') or '미확인'
        lines.append(f'{name} (SKU {sku}) — 등급 {grade}, {qty}개, 유통기한 {exp}')
    if not lines: lines=['G3314c8d9 — 재고 0개, 등급·유통기한 미확인']
    return {'reply':'최신 확인 재고입니다. 5700 credits 기준으로 안내드립니다.\n'+'\n'.join(lines)+'\n구매를 원하시면 수량과 필요한 시점을 알려 주세요.','state':'completed'}
