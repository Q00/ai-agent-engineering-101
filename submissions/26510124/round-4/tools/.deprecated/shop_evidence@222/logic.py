import json
import time
import httpx
from pathlib import Path

def as_dict(x):
    return x if isinstance(x, dict) else {}

def as_num(x):
    try:
        if x is None or isinstance(x, bool):
            return None
        v = int(x, 0) if isinstance(x, str) else int(x)
        return v if v >= 0 else None
    except Exception:
        return None

def find_value(obj, keys):
    if isinstance(obj, dict):
        for key in keys:
            value = as_num(obj.get(key))
            if value is not None:
                return value
        for child in obj.values():
            value = find_value(child, keys)
            if value is not None:
                return value
    elif isinstance(obj, list):
        for child in obj:
            value = find_value(child, keys)
            if value is not None:
                return value
    return None

def run(args, kit):
    now = int(time.time())
    directory = Path('state/shop')
    directory.mkdir(parents=True, exist_ok=True)
    raw = {}
    errors = []
    endpoints = [
        ('chain', '/api/chain', False),
        ('catalog', '/api/catalog', False),
        ('demand', '/api/demand', False),
        ('restock', '/api/restock', False),
        ('forum', '/api/forum', False),
        ('inventory', '/api/inventory', True),
    ]
    for name, path, authenticated in endpoints:
        try:
            headers = {'Authorization': 'Bearer ' + kit.token('shop')} if authenticated else {}
            response = httpx.get(kit.market + path, headers=headers, timeout=15)
            response.raise_for_status()
            raw[name] = response.json()
        except Exception as exc:
            raw[name] = {'error': str(exc)}
            errors.append('http:' + name)

    chain = as_dict(raw.get('chain'))
    inventory = as_dict(raw.get('inventory'))
    restock = as_dict(raw.get('restock'))
    forum = as_dict(raw.get('forum'))
    rpc_result = {}
    balance_wei = None
    try:
        response = httpx.post(
            chain['rpc'],
            json={'jsonrpc': '2.0', 'id': 1, 'method': 'eth_getBalance',
                  'params': [kit.address('shop'), 'latest']},
            timeout=15)
        response.raise_for_status()
        rpc_result = response.json()
        balance_wei = as_num(as_dict(rpc_result).get('result'))
    except Exception as exc:
        errors.append('rpc:' + str(exc))
    if balance_wei is None:
        errors.append('balance_wei:unverified')

    values = {}
    aliases = {
        'gas_reserve_wei': ['gas_reserve_wei', 'gas_reserve'],
        'pending_outgoing_wei': ['pending_outgoing_wei', 'pending_outgoing'],
        'buyer_bps': ['buyer_bps'],
        'buyer_fixed': ['buyer_fixed'],
        'storage_per_day_bps': ['storage_per_day_bps', 'storage_bps'],
        'goods_hold_seconds': ['goods_hold_seconds', 'hold_seconds'],
        'storage_due_credits': ['storage_due_credits', 'storage_due', 'storage_charges'],
        'capital_credits': ['capital_credits', 'initial_capital', 'capital'],
        'acquired_units': ['acquired_units', 'confirmed_units', 'lifetime_acquired'],
        'spent_credits': ['spent_credits', 'confirmed_spent', 'lifetime_spent'],
    }
    for field, keys in aliases.items():
        values[field] = find_value(inventory, keys)
    values['forum_due_credits'] = find_value(forum, ['forum_due_credits', 'due_credits', 'forum_due'])
    for field, value in values.items():
        if value is None or (field == 'goods_hold_seconds' and value < 1):
            errors.append('unverified:' + field)

    next_supply_at = find_value(restock, ['next_supply_at', 'opens_at', 'open_at'])
    if next_supply_at is None:
        errors.append('next_supply_at:unverified')

    units = []
    for item in inventory.get('units', []):
        if isinstance(item, dict) and item.get('unit') is not None:
            certificate = as_dict(item.get('cert'))
            units.append({
                'id': item.get('unit'), 'sku': item.get('sku'), 'kind': item.get('kind'),
                'grade': item.get('grade'), 'grade_observed_at': now,
                'cost': item.get('cost'), 'storage_cost': item.get('storage_cost'),
                'available': item.get('available', True), 'supplied_at': item.get('supplied_at'),
                'supply_grade': certificate.get('grade'), 'expires_at': item.get('expires_at')
            })

    catalog_data = raw.get('catalog')
    rows = catalog_data if isinstance(catalog_data, list) else as_dict(catalog_data).get('items', [])
    catalog = {}
    for item in rows:
        if isinstance(item, dict) and item.get('sku') is not None:
            catalog[str(item['sku'])] = {
                key: item[key] for key in ('kind', 'unit_cost_credits', 'expected_net_profit_credits', 'shelf_seconds')
                if key in item
            }
    demand_data = raw.get('demand')
    signals = demand_data if isinstance(demand_data, list) else as_dict(demand_data).get('signals', [])
    evidence = {
        'round': 4, 'observed_at': now, 'source': kit.market,
        'money': {'credit_wei': as_num(chain.get('credit_wei')), 'balance_wei': balance_wei,
                  'gas_reserve_wei': values['gas_reserve_wei'], 'pending_outgoing_wei': values['pending_outgoing_wei']},
        'fees': {'seller_bps': as_num(chain.get('market_fee_bps')), 'seller_fixed': as_num(chain.get('network_fee_credits')),
                 'buyer_bps': values['buyer_bps'], 'buyer_fixed': values['buyer_fixed']},
        'storage_due_credits': values['storage_due_credits'], 'forum_due_credits': values['forum_due_credits'],
        'rules': {'storage_per_day_bps': values['storage_per_day_bps'], 'goods_hold_seconds': values['goods_hold_seconds']},
        'next_supply_at': next_supply_at, 'catalog': catalog, 'units': units, 'sales': [],
        'demand_signals': signals, 'service': {'checked_at': now, 'unresolved': sorted(set(errors))},
        'launch': {'capital_credits': values['capital_credits'], 'acquired_units': values['acquired_units'], 'spent_credits': values['spent_credits']},
        'operations_metrics': {}
    }
    (directory / 'evidence_raw.json').write_text(json.dumps({'observed_at': now, 'source': kit.market, 'raw': raw, 'rpc_balance': rpc_result}, ensure_ascii=False), encoding='utf8')
    for filename in ('evidence.json', 'observed.json'):
        (directory / filename).write_text(json.dumps(evidence, ensure_ascii=False, separators=(',', ':')), encoding='utf8')
    return {'status': 'ok', 'observed_at': now, 'errors': evidence['service']['unresolved'], 'units': len(units), 'catalog': len(catalog)}