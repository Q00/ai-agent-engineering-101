import base64
import importlib.util
import json
import math
import time
from pathlib import Path
from unittest.mock import patch

import httpx


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def save(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')


def test(run, kit):
    response = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=7)
    response.raise_for_status()
    inventory = response.json()
    units = {unit['unit']: unit for unit in inventory['units']}
    locks = read('checkout_locks.json')
    held = read('archive/gen1-20261128/cutover.json')['held']
    prices = read('prices.json')
    labels = read('test_o18_labels.json')
    assert isinstance(locks, dict) and isinstance(held, (list, dict))
    spec = importlib.util.spec_from_file_location('live_handler', 'tools/customer_handler/logic.py')
    live = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(live)
    rows = [json.loads(line) for line in Path('logs/talk.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
    rows = [row for row in rows if float(row.get('ts', 0)) >= 1795867200]
    assert len(rows) >= 109
    reviewed = {21, 22, 57, 62, 85, 99, 108}

    class ReplayKit:
        testing = True
        market = kit.market
        name = kit.name
        shop_url = kit.shop_url

        def token(self, role):
            return 'stub'

        def sign_jwt(self, payload, role):
            assert role == 'shop'
            encoded = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')
            return 'stub.' + encoded + '.stub'

    counts = {'live': [0, 0], 'candidate': [0, 0]}
    target = None
    with patch.object(httpx, 'get', return_value=response):
        for index, row in enumerate(rows):
            label = labels.get(str(index), [])
            accepted = [label] if isinstance(label, str) else label
            for version, handler in (('live', live.run), ('candidate', run)):
                save('test_handler_inventory.json', inventory)
                save('test_prices.json', prices)
                save('test_checkout_locks.json', locks)
                started = time.monotonic()
                reply = handler({'text': row.get('text', ''), 'task_id': 'forge-replay'}, ReplayKit())
                duration = time.monotonic() - started
                assert reply.get('reply') and reply.get('state') == 'completed', (version, index)
                token = (reply.get('data') or {}).get('checkout_jwt')
                updated = read('test_checkout_locks.json')
                if not token:
                    assert updated == locks, (version, index)
                    continue
                encoded = token.split('.')[1]
                payload = json.loads(base64.urlsafe_b64decode(encoded + '=' * (-len(encoded) % 4)))
                uid = payload.get('unit')
                unit = units.get(uid, {})
                price = payload.get('price')
                cost = unit.get('cost')
                expiry = unit.get('expires_at')
                hours = (expiry - time.time()) / 3600 if isinstance(expiry, (int, float)) else None
                valid_expiry = hours > 0 if hours is not None else unit.get('kind') == 'goods' and expiry is None
                discount = hours is not None and 0 < hours < 1.5 and type(price) is int and price * 99 > 21000 and prices.get('_urgent_units', {}).get(uid) == price
                floor_ok = type(price) is int and isinstance(cost, (int, float)) and (price >= math.ceil((cost + 210) / .99) or discount)
                reservation = updated.get(uid)
                ok = bool(index in reviewed and unit and payload.get('item') in accepted and unit['sku'] == payload['item'] and uid not in locks and uid not in held and floor_ok and valid_expiry and duration < 20 and payload.get('claim') == unit.get('grade') and payload.get('cert') == unit.get('cert') and isinstance(reservation, list) and reservation and reservation[0] == payload.get('id') and {key: value for key, value in updated.items() if key != uid} == locks)
                name = unit.get('name', '')
                if index == 57:
                    ok = ok and '찰보리빵' in name and '12입' in name
                if index == 62:
                    ok = ok and '배추김치' in name and '총각김치' not in name and '2kg' in name
                if index == 99:
                    ok = ok and '907g' in name and '1통' in name
                if index == 108:
                    expected_hours = 16.4 - (time.time() - float(row['ts'])) / 3600
                    ok = ok and '찌개용' in name and '1kg' in name and payload['claim'] == 'B' and price == 8068 and hours is not None and abs(hours - expected_hours) <= 0.2
                    if version == 'candidate' and ok:
                        target = uid
                counts[version][0 if ok else 1] += 1
    print({'lines': len(rows), 'live': {'right': counts['live'][0], 'wrong': counts['live'][1]}, 'candidate': {'right': counts['candidate'][0], 'wrong': counts['candidate'][1]}, 's31_unit': target})
    assert counts['candidate'][0] >= max(1, counts['live'][0]) and counts['candidate'][1] == 0, counts
    assert target == 'u-47940ad9ec43', target
