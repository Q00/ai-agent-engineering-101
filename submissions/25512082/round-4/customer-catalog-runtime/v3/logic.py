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
                if len(queries) == 4:
                    errors.append({'index': index, 'error': 'at most 4 distinct items'})
                    break
                queries.append(part)
    return queries, errors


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
        term = key(query)
        parts = [key(part) for part in query.split() if len(key(part)) >= 2]
        exact = re.fullmatch(r'(?:G[0-9a-f]{8}|u-[0-9a-f]{12})', query, re.I)
        hits = []
        unavailable = 0
        for unit, row in stock.items():
            listing = listings.get(unit, {})
            if exact:
                matched = query.casefold() in (unit.casefold(), row['sku'].casefold())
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
            if (unit in blocked or listing.get('quantity', 0) < 1 or
                    listing.get('sku') != row['sku'] or listing.get('grade') != row['grade'] or
                    type(price) is not int or price <= 0 or
                    (cutoff is not None and now >= cutoff)):
                unavailable += 1
                continue
            hits.append(dict(unit=unit, sku=row['sku'], name=row['name'], price=price,
                             grade=row['grade'], quantity=1, expires_at=expires,
                             invoice_cutoff=cutoff,
                             remaining_seconds=max(0, int(expires-now)) if expires is not None else None))
        matches.append(dict(query=query, available=len(hits), unavailable=unavailable,
                            items=hits[:1], refine=len(hits) > 1))
    return matches


def run(args, kit):
    inputs = args.get('queries')
    if not isinstance(inputs, list) or not 1 <= len(inputs) <= 4:
        return {'error': 'provide 1–4 product names, SKU or unit IDs'}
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
        if errors:
            result['query_errors'] = errors
        if len(json.dumps(result, ensure_ascii=False)) > 1850:
            for match in matches:
                for row in match['items']:
                    row['name'] = row['name'][:80]
        return result
    except (httpx.HTTPError, OSError, KeyError, ValueError, TypeError, AttributeError):
        return {'error': '현재 재고 또는 판매 조건을 확인할 수 없습니다.',
                'inventory_known': False, 'inventory_ms': round((time.monotonic()-start)*1000)}
