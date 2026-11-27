import httpx, json, time, os

def run(args, kit):
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    try:
        units = httpx.get(kit.market + '/api/inventory', headers=h, timeout=15).json().get('units', []) or []
    except Exception:
        units = []
    bal = None
    try:
        b = httpx.get(kit.market + '/api/balance', headers=h, timeout=15).json()
        bal = b.get('balance', b.get('credits'))
    except Exception:
        pass
    unmet = 0
    try:
        with open('unmet_requests.jsonl', encoding='utf-8') as f:
            unmet = sum(1 for _ in f)
    except Exception:
        pass
    val = sum(int(u.get('cost', 0) or 0) for u in units)
    st = {'updated': int(time.time()), 'shop_wallet': kit.address('shop'), 'wallet_credits': bal, 'stock_units': len(units), 'stock_value_at_cost': val, 'sales_today': None, 'revenue_today': None, 'top_needs': ['우유', '두유', '커피', '쌀', '면', '두부'], 'unmet_requests': unmet, 'last_actions': ['card.json 갱신', 'policy.json 갱신']}
    os.makedirs('app', exist_ok=True)
    with open('app/status.json', 'w', encoding='utf-8') as f:
        json.dump(st, f, ensure_ascii=False)
    return {'written': True, 'units': len(units), 'value': val, 'balance': bal}
