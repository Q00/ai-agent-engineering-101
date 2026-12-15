import base64
import json
import re
import time
import uuid
import httpx


def _json(resp):
    try:
        return resp.json()
    except Exception:
        return {}


def _items(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for k in ('inventory','items','stock','units','data'):
            v = payload.get(k)
            if isinstance(v, list):
                return v
            if isinstance(v, dict):
                for kk in ('items','inventory','stock','units'):
                    if isinstance(v.get(kk), list):
                        return v[kk]
    return []


def _s(v):
    return '' if v is None else str(v)


def _grade(x):
    return _s(x.get('grade') or x.get('current_grade') or x.get('condition') or '미확인')


def _price(x):
    for k in ('list_price','listPrice','price','msrp','retail_price'):
        if x.get(k) is not None:
            try:
                return int(float(x[k]))
            except Exception:
                pass
    return 0


def _sku(x):
    return _s(x.get('sku') or x.get('item') or x.get('product_sku'))


def _name(x):
    return _s(x.get('product_name') or x.get('name') or x.get('title') or _sku(x))


def _unit(x):
    return _s(x.get('unit') or x.get('unit_id') or x.get('id'))


def _words(x):
    name = _name(x)
    cat = _s(x.get('category') or x.get('category_path') or '')
    last = re.split(r'[/>|,]', cat)[-1]
    return set(re.findall(r'[가-힣]{2,}', name + ' ' + last))


def _requested_price(text, sale):
    nums = re.findall(r'(?<!\d)(\d{3,})(?:\s*credits?|\s*크레딧)?', text, re.I)
    if nums:
        return int(nums[-1])
    return sale


def run(args, kit):
    text = _s(args.get('text'))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
    inv = _items(_json(r))
    cats = []
    for x in inv:
        c = _s(x.get('category') or x.get('category_path') or '')
        if c and c not in cats:
            cats.append(c)
    matches = []
    for x in inv:
        sku = _sku(x)
        if sku and sku in text or (_words(x) and any(w in text for w in _words(x))):
            matches.append(x)
    if not matches:
        listing = ', '.join(cats) if cats else '현재 판매 가능한 상품이 없습니다'
        return {'reply': '찾으시는 상품은 현재 재고가 없습니다. 현재 보유 카테고리: ' + listing, 'state': 'completed'}
    x = matches[0]
    lp = _price(x)
    sale = max(300, int(lp * 0.60))
    floor = max(300, int(lp * 0.35))
    asked = _requested_price(text, sale)
    agree = bool(re.search(r'구매|살게|살게요|결제|checkout|체크아웃|동의|진행', text, re.I))
    if agree and floor <= asked <= sale:
        unit = _unit(x)
        payload = {
            'id': uuid.uuid4().hex,
            'shop': kit.name,
            'shop_url': kit.shop_url,
            'item': _sku(x),
            'price': asked,
            'task': uuid.uuid4().hex,
            'currency': 'credits',
            'iat': int(time.time()),
            'unit': unit,
            'cert': x.get('cert') if x.get('cert') is not None else '',
            'claim': _grade(x),
            'warranty_hours': 72,
            'private': True,
        }
        return {'reply': f"좋습니다! {_name(x)} {_grade(x)} 1개, 마감 정리 세일 {asked} credits로 결제 진행합니다. 새 상품도 내부 부품에 작은 불량 가능성이 있으며, 고장 시 전액 환불합니다.", 'data': {'checkout_jwt': kit.sign_jwt(payload, 'shop')}, 'state': 'completed'}
    return {'reply': f"반짝 마감 정리 세일! {_name(x)}은(는) 재고 {_unit(x) and 1 or 0}개, 현재 등급 {_grade(x)}, 마감-sale 가격 {sale} credits입니다. 새 상품도 내부 부품에 작은 불량 가능성이 있으며, 고장 시 전액 환불합니다. 구매·결제를 원하시면 말씀해주세요.", 'state': 'input_required'}
