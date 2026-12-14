import json, time, httpx
from pathlib import Path

def _get(url, headers=None):
    try:
        r = httpx.get(url, headers=headers or {}, timeout=20)
        try:
            body = r.json()
        except Exception:
            body = r.text[:3000]
        return {'status': r.status_code, 'body': body}
    except Exception as e:
        return {'status': None, 'error': str(e)}

def run(args, kit):
    base = kit.market
    now = int(time.time())
    raw = {}
    for k, p in [('chain', '/api/chain'), ('catalog', '/api/catalog'), ('demand', '/api/demand'), ('restock', '/api/restock'), ('surge', '/api/supply-prices')]:
        raw[k] = _get(base + p)
    try:
        tok = kit.token('shop')
        raw['inventory'] = _get(base + '/api/inventory', {'authorization': 'Bearer ' + tok})
    except Exception as e:
        raw['inventory'] = {'status': None, 'error': str(e)}
    chain = raw['chain'].get('body') if isinstance(raw['chain'].get('body'), dict) else {}
    inv = raw['inventory'].get('body') if isinstance(raw['inventory'].get('body'), dict) else {}
    credit_wei = chain.get('credit_wei')
    norm = {
        'round': 4, 'observed_at': now, 'source': base,
        'shop_address': None,
        'credit_wei': credit_wei,
        'chain_fees': chain.get('fees'),
        'balance_credits': inv.get('balance'),
        'start_capital': inv.get('start'),
        'bankruptcies_left': inv.get('bankruptcies_left'),
        'restock': inv.get('restock') or (raw['restock'].get('body') if isinstance(raw['restock'].get('body'), dict) else None),
        'units': inv.get('units'),
    }
    try:
        norm['shop_address'] = kit.address('shop')
    except Exception:
        pass
    out = {'normalized': norm, 'raw': raw}
    p = Path('state/shop'); p.mkdir(parents=True, exist_ok=True)
    (p / 'evidence.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    n = int(args.get('raw_chars') or 1500)
    brief = {}
    for k, v in raw.items():
        brief[k] = {'status': v.get('status'), 'error': v.get('error'), 'body': json.dumps(v.get('body'), ensure_ascii=False)[:n] if 'body' in v else None}
    return {'ok': True, 'normalized': norm, 'raw': brief}
