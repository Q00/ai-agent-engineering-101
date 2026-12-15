import json

import httpx

URL = 'https://market.ourolabs.ai/api/catalog'
MAX_BODY = 4194304


def rows(doc):
    if isinstance(doc, dict):
        for k in ('items', 'catalog', 'skus', 'products'):
            if k in doc and isinstance(doc[k], (list, dict)):
                doc = doc[k]
                break
    if isinstance(doc, dict):
        doc = [{**v, 'sku': v.get('sku', k)} for k, v in doc.items() if isinstance(v, dict)]
    if not isinstance(doc, list) or not doc:
        raise ValueError('bad_catalog')
    out, seen = [], set()
    for item in doc:
        if not isinstance(item, dict):
            raise ValueError('bad_catalog_row')
        sku = item.get('sku', item.get('id'))
        name, category, kind, price = (item.get(k) for k in ('name', 'category', 'kind', 'list_price'))
        if any(not isinstance(x, str) or not x or len(x) > 160 for x in (sku, name, category)) or sku in seen or kind not in ('goods', 'food') or type(price) is not int or price <= 0:
            raise ValueError('bad_catalog_row')
        seen.add(sku)
        out.append({'sku': sku, 'name': name, 'category': category, 'kind': kind, 'list_price': price})
    return out


def find(args, client):
    q, cat, kind = args.get('q', ''), args.get('category', ''), args.get('kind')
    lo, hi = args.get('min_price', 0), args.get('max_price')
    off, limit = args.get('offset', 0), args.get('limit', 8)
    if any(not isinstance(x, str) or len(x) > 100 for x in (q, cat)) or kind not in (None, 'goods', 'food') or type(lo) is not int or lo < 0 or (hi is not None and (type(hi) is not int or hi < lo)) or type(off) is not int or off < 0 or type(limit) is not int or not 1 <= limit <= 15:
        return {'ok': False, 'error': 'invalid_arguments'}
    body = bytearray()
    try:
        with client.stream('GET', URL, headers={'Accept': 'application/json', 'Accept-Encoding': 'identity'}) as r:
            if r.status_code != 200:
                return {'ok': False, 'error': 'http_error', 'status': r.status_code}
            if r.headers.get('content-encoding', 'identity').lower() != 'identity':
                return {'ok': False, 'error': 'unexpected_encoding'}
            for chunk in r.iter_bytes():
                if len(body) + len(chunk) > MAX_BODY:
                    return {'ok': False, 'error': 'catalog_too_large'}
                body.extend(chunk)
        items = rows(json.loads(body))
    except httpx.RequestError:
        return {'ok': False, 'error': 'catalog_unreachable'}
    except (ValueError, TypeError, RecursionError):
        return {'ok': False, 'error': 'invalid_catalog'}
    cat = cat.strip().casefold()
    words = q.casefold().split()
    matched = [i for i in items if (not cat or i['category'].casefold() == cat) and (kind is None or i['kind'] == kind) and lo <= i['list_price'] and (hi is None or i['list_price'] <= hi) and all(w in (i['sku'] + ' ' + i['name']).casefold() for w in words)]
    matched.sort(key=lambda i: (i['list_price'], i['sku']))
    page = []
    for i in matched[off:off+limit]:
        if page and len(json.dumps(page + [i], ensure_ascii=True)) > 4200:
            break
        page.append(i)
    end = off + len(page)
    return {'ok': True, 'matched': len(matched), 'items': page, 'next_offset': end if end < len(matched) else None}


def run(args, kit):
    with httpx.Client(timeout=8, trust_env=False, follow_redirects=False) as client:
        return find(args, client)
