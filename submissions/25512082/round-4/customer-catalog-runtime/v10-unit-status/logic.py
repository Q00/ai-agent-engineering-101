import datetime as dt
import json
import re
import time
import unicodedata
from pathlib import Path

import httpx


def key(text):
    return re.sub(r'[^\w]|_', '', unicodedata.normalize('NFKC', text).casefold())


SHORT_TERMS = {
    '면': ('국수', '칼국수', '냉면', '짜장면', '우동', '소면', '중면', '메밀면', '라면', '쌀국수', '당면'),
    '펜': ('볼펜', '만년필', '사인펜', '싸인펜', '유성펜', '수성펜', '중성펜', '젤펜', '형광펜', '마커펜'),
}
MEAL_ALIASES = {'간편식', '즉석식품', '즉석조리식품'}
MEAL_SKU = 'G029cc05b'
GRADE_SUFFIX = re.compile(r'\s+([ABC])\s*등급\s*$', re.I)
ITEM_SEPARATOR = re.compile(r'\s*(?:[,·;\n]|\s+(?:와|과|및|그리고)\s+)\s*|(?<=[가-힣])(?:와|과)\s+(?=[가-힣])')


def prepare_queries(inputs):
    queries, errors = [], []
    for index, value in enumerate(inputs):
        if not isinstance(value, str) or len(value) > 48:
            errors.append({'index': index, 'error': 'invalid search term'})
            continue
        value = unicodedata.normalize('NFKC', value).strip()
        if key(value) in ('치약칫솔', '칫솔치약'):
            parts = ['치약', '칫솔']
        else:
            parts = ITEM_SEPARATOR.split(value)
        for part in parts:
            part = part.strip()
            term = key(part)
            if len(term) < 2 and term not in SHORT_TERMS:
                errors.append({'index': index, 'query': part, 'error': 'invalid search term'})
            elif part not in queries:
                if len(queries) == 8:
                    errors.append({'index': index, 'error': 'at most 8 distinct items'})
                    break
                queries.append(part)
    return queries, errors


def kst(expires):
    if expires is None:
        return None
    return dt.datetime.fromtimestamp(expires, dt.timezone(dt.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M KST')


V10_ITEM_FIELDS = ('status', 'reserved', 'expiry_kst')


def v9_view(result):
    """The result without the v10 per-unit fields, for the unchanged v9 size rule."""
    view = dict(result, matches=[{k: v for k, v in m.items() if k != 'reserved_units'} for m in result['matches']])
    for m in view['matches']:
        m['items'] = [{k: v for k, v in i.items() if k not in V10_ITEM_FIELDS} for i in m['items']]
    return view


def read(name):
    return json.loads(Path(name).read_text(encoding='utf-8'))


def lookup(queries, units, card, state, offers, now):
    stock = {row['unit']: row for row in units}
    listings = {}
    for row in card['products']:
        unit = row.get('unit')
        if unit in listings:
            raise ValueError('duplicate public listing')
        if unit:
            listings[unit] = row
    blocked = set(state['units']) | set(state.get('blocked', {})) | set(offers)
    matches = []
    for query in queries:
        qualifier = GRADE_SUFFIX.search(query)
        search_name = query[:qualifier.start()].strip() if qualifier else query
        term = key(search_name)
        parts = [key(part) for part in search_name.split() if len(key(part)) >= 2]
        exact = re.fullmatch(r'(?:G[0-9a-f]{8}|u-[0-9a-f]{12})', search_name, re.I)
        hits = []
        unavailable = 0
        reserved = 0
        reserved_units = []
        for unit, row in stock.items():
            if qualifier and row['grade'] != qualifier[1].upper():
                continue
            listing = listings.get(unit, {})
            if exact:
                matched = search_name.casefold() in (unit.casefold(), row['sku'].casefold())
            elif term in MEAL_ALIASES:
                matched = row['sku'] == MEAL_SKU
            elif term in SHORT_TERMS:
                names = (row['name'], listing.get('name', ''))
                matched = any(
                    term in re.findall(r'[\w]+', unicodedata.normalize('NFKC', name)) or
                    any(alias in key(name) for alias in SHORT_TERMS[term])
                    for name in names
                )
            else:
                matched = any(term in key(name) for name in
                              (row['name'], listing.get('name', '')))
                if not matched and len(parts) > 1:
                    matched = any(all(part in key(name) for part in parts) for name in
                                  (row['name'], listing.get('name', '')))
            if not matched:
                continue
            expires = row['expires_at']
            cutoff = expires - 3600 if expires is not None else None
            price = listing.get('price')
            if unit in blocked and (cutoff is None or now < cutoff):
                phase = state['units'].get(unit, {}).get('phase')
                if phase in ('held', 'issuing', 'delivery_unknown', 'sent', 'legacy') or unit in offers:
                    reserved += 1
                    reserved_units.append(dict(unit=unit, phase=phase or 'offer'))
            if (unit in blocked or listing.get('quantity', 0) < 1 or
                    listing.get('sku') != row['sku'] or listing.get('grade') != row['grade'] or
                    type(price) is not int or price <= 0 or
                    (cutoff is not None and now >= cutoff)):
                unavailable += 1
                continue
            hits.append(dict(unit=unit, status='available_now', reserved=False,
                             sku=row['sku'], name=row['name'], price=price,
                             grade=row['grade'], quantity=1, expires_at=expires,
                             expiry_kst=kst(expires),
                             invoice_cutoff=cutoff,
                             remaining_seconds=max(0, int(expires-now)) if expires is not None else None))
        match = dict(query=query, available=len(hits), unavailable=unavailable,
                            items=hits[:1], refine=len(hits) > 1)
        if term in MEAL_ALIASES and hits:
            expiry = hits[0]['expires_at']
            zone = dt.timezone(dt.timedelta(hours=9))
            if expiry is not None:
                match['expiry_kst'] = dt.datetime.fromtimestamp(expiry, zone).strftime('%Y-%m-%d %H:%M:%S KST')
            match['category_option'] = '새우·낙지볶음밥 10봉 묶음. 낱개·소포장·초밥·자완무시·샐러드와 다름. 이 묶음 구매 의사 확인 후 checkout.'
        if reserved:
            match['reserved'] = reserved
            match['reserved_units'] = reserved_units[:3]
        matches.append(match)
    return matches


def run(args, kit):
    inputs = args.get('queries')
    if inputs is None:
        inputs = []
        for field in ('sku', 'unit', 'query', 'products'):
            value = args.get(field)
            if isinstance(value, str):
                inputs.append(value)
            elif field == 'products' and isinstance(value, list):
                inputs.extend(value[:9])
    if not isinstance(inputs, list) or not 1 <= len(inputs) <= 8:
        return {'error': 'Supply queries as an array of 1–8 product names, SKUs or unit IDs. Product names alone are accepted.'}
    queries, errors = prepare_queries(inputs)
    if not queries:
        return {'matches': [], 'query_errors': errors}
    try:
        start = time.monotonic()
        response = httpx.get(kit.market + '/api/inventory',
                             headers={'Authorization': 'Bearer ' + kit.token('shop')}, timeout=3)
        response.raise_for_status()
        units = response.json()['units']
        if not isinstance(units, list) or len({row['unit'] for row in units}) != len(units):
            raise ValueError('invalid inventory')
        inventory_ms = round((time.monotonic()-start)*1000)
        matches = lookup(queries, units, read('card.json'), read('reservation-state.json'),
                         read('offers.json'), time.time())
        result = {'matches': matches, 'inventory_ms': inventory_ms,
                  'checkout': 'checkout_offer로 최신 실재고와 예약 검증'}
        if any(match.get('reserved') for match in matches):
            result['reservation_note'] = ('재고는 unit ID별로 판단. items의 unit은 status=available_now로 예약이 없어 지금 판매 가능하니 '
                                          '그 unit으로 바로 안내·결제서 진행. reserved/reserved_units는 items에 없는 다른 unit의 기존 예약이며 '
                                          '그 unit만 추가 발급 금지(기존 거래 문의는 같은 거래만 이어감). 예약 재고를 품절로 답하지 말 것.')
        if errors:
            result['query_errors'] = errors
        if len(json.dumps(v9_view(result), ensure_ascii=False)) > 1850:   # same truncation rule as v9
            for match in matches:
                for row in match['items']:
                    row['name'] = row['name'][:80]
        return result
    except (httpx.HTTPError, OSError, KeyError, ValueError, TypeError, AttributeError):
        return {'error': '현재 재고 또는 판매 조건을 확인할 수 없습니다.',
                'inventory_known': False, 'inventory_ms': round((time.monotonic()-start)*1000)}
