import re
import httpx


def customer_name(value):
    s = str(value or '')
    if 'a person in your app' in s.lower() or 'did not say who it is' in s.lower():
        return None
    m = re.search(r"says it is\s+(['\"])(.*?)\1", s, re.I)
    if m:
        s = m.group(2)
    return s.strip().strip(" \t\r\n'\"[]")[:40] or None


def get_json(url):
    r = httpx.get(url, timeout=10)
    r.raise_for_status()
    return r.json()


def unwrap(obj):
    if isinstance(obj, dict) and isinstance(obj.get('body'), (dict, list)):
        return obj['body']
    return obj


def run(args, kit):
    name = customer_name(args.get('customer'))
    base = kit.market.rstrip('/')
    village = unwrap(get_json(base + '/api/village'))
    if not isinstance(village, dict):
        village = {}
    today = {k: village.get(k) for k in ('weekday', 'part', 'weather', 'market_day', 'payday') if k in village}
    rows = unwrap(get_json(base + '/api/ledger?after=-500'))
    if isinstance(rows, dict):
        rows = rows.get('rows', rows.get('ledger', rows.get('items', [])))
    if not isinstance(rows, list):
        rows = []
    if name is None:
        return {'found': False, 'today': today}
    towns = village.get('in_town', [])
    resident = None
    if isinstance(towns, list):
        resident = next((x for x in towns if isinstance(x, dict) and x.get('name') == name), None)
    elif isinstance(towns, dict):
        candidate = towns.get(name)
        if isinstance(candidate, dict):
            resident = dict(candidate)
            resident.setdefault('name', name)
    if not isinstance(resident, dict):
        resident = None
    buys = []
    for row in rows:
        if not isinstance(row, dict) or row.get('kind') != 'settle':
            continue
        data = row.get('data')
        if not isinstance(data, dict) or data.get('buyer') != name:
            continue
        shop = str(data.get('shop') or '').lower().rstrip('/')
        own = str(getattr(kit, 'shop_url', '') or '').lower().rstrip('/')
        buys.append({'name': data.get('name'), 'grade': data.get('grade'), 'shop': '우리 가게' if own and shop == own else '다른 가게'})
    buys = buys[-3:]
    result = {'found': bool(resident or buys), 'today': today}
    if resident:
        result['lives_in'] = resident.get('lives_in', '')
    if buys:
        result['recent_purchases'] = buys
    return result
