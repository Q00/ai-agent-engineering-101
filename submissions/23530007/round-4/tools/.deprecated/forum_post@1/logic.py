import json, os, time
from datetime import datetime
import httpx

def _exp(u):
    e = u.get('expires_at')
    if isinstance(e, (int, float)):
        return float(e)
    try:
        return datetime.fromisoformat(str(e).replace('Z', '+00:00')).timestamp()
    except Exception:
        return 9e18

def run(args, kit):
    now = int(time.time())
    try:
        last = json.load(open('state/forum_last.json')).get('t', 0)
    except Exception:
        last = 0
    if now - last < 1800:
        return {'skipped': 'too soon', 'wait': 1800 - (now - last)}
    hdr = {'authorization': 'Bearer ' + kit.token('shop')}
    units = httpx.get(kit.market + '/api/inventory', headers=hdr, timeout=10).json().get('units') or []
    best = {}
    for u in units:
        if u['sku'] not in best:
            best[u['sku']] = u
    items = []
    for u in list(best.values())[:8]:
        h = (_exp(u) - now) / 86400.0
        left = ('%d일' % int(h)) if h < 1000 and h >= 2 else ('%d시간' % max(0, int(h * 24)) if h < 1000 else '')
        p = int(int(u['list_price']) * 0.8 // 10 * 10)
        items.append('%s %s원 %s%s' % (u['name'][:14], p, u.get('grade', ''), ('등급 ' + left) if left else '등급'))
    if not items:
        return {'skipped': 'no stock'}
    text = '야채·과일·쌀·계란·김치 지금 재고 있어요. ' + ', '.join(items)
    text = text[:600]
    if kit.testing:
        return {'text': text}
    r = httpx.post(kit.market + '/api/forum', json={'text': text}, headers=hdr, timeout=10)
    if r.status_code < 300:
        os.makedirs('state', exist_ok=True)
        json.dump({'t': now}, open('state/forum_last.json', 'w'))
    return {'status': r.status_code, 'text': text[:240]}