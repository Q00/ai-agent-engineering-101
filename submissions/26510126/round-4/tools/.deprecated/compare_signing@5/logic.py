import base64
import importlib.util
import json
import math
import time
from pathlib import Path
from unittest.mock import patch

import httpx


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def save(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')


def replay_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.run


def run(args, kit):
    response = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=8)
    response.raise_for_status()
    inventory = response.json()
    units = {unit['unit']: unit for unit in inventory['units']}
    locks = load('checkout_locks.json')
    held = load('archive/gen1-20261128/cutover.json')['held']
    labels = load('test_o18_labels.json')
    prices = load('prices.json')
    if not isinstance(locks, dict) or not isinstance(held, (dict, list)):
        raise ValueError('예약 또는 보류 파일 구조 확인 필요')
    save('test_prices.json', prices)
    variants = {'live': replay_module('replay_live', 'tools/customer_handler/logic.py')}
    if not args.get('live_only'):
        variants['candidate'] = replay_module('replay_candidate', 'test_handler_choice_logic.py')

    class ReplayKit:
        market = kit.market
        name = kit.name
        shop_url = kit.shop_url
        testing = True

        def token(self, role):
            return 'stub'

        def sign_jwt(self, payload, role):
            encoded = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')
            return 'stub.' + encoded + '.stub'

    # Reviewed against the original requests. Any signing row without a reviewed condition is counted wrong.
    reviewed = {21, 22, 57, 62, 85, 99, 108}
    counts = {name: {'right': 0, 'wrong': 0} for name in variants}
    rows, errors = [], []
    with patch.object(httpx, 'get', return_value=response):
        for line in Path('logs/talk.jsonl').read_text(encoding='utf-8').splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            ts = float(record.get('ts', 0))
            if ts < 1795867200:
                continue
            index = len(rows)
            text = record.get('text', '')
            label = labels.get(str(index), [])
            skus = [label] if isinstance(label, str) else label
            row = {'index': index, 'ts': ts, 'text': text, 'label': label}
            for name, handler in variants.items():
                try:
                    save('test_checkout_locks.json', locks)
                    started = time.monotonic()
                    reply = handler({'text': text, 'task_id': 'strict-replay'}, ReplayKit())
                    duration = time.monotonic() - started
                    token = (reply.get('data') or {}).get('checkout_jwt')
                    payload, ok = None, None
                    if token:
                        encoded = token.split('.')[1]
                        payload = json.loads(base64.urlsafe_b64decode(encoded + '=' * (-len(encoded) % 4)))
                        unit = units.get(payload.get('unit'), {})
                        uid = unit.get('unit')
                        price = payload.get('price')
                        expiry = unit.get('expires_at')
                        hours = (expiry - time.time()) / 3600 if isinstance(expiry, (int, float)) else None
                        valid_expiry = hours > 0 if hours is not None else unit.get('kind') == 'goods' and expiry is None
                        discount = hours is not None and 0 < hours < 1.5 and type(price) is int and price * 99 > 21000 and prices.get('_urgent_units', {}).get(uid) == price
                        cost = unit.get('cost')
                        floor_ok = type(price) is int and isinstance(cost, (int, float)) and (price >= math.ceil((cost + 210) / .99) or discount)
                        reservation = load('test_checkout_locks.json').get(uid)
                        ok = bool(index in reviewed and uid and payload.get('item') in skus and unit['sku'] == payload['item'] and uid not in locks and uid not in held and floor_ok and valid_expiry and duration < 20 and payload.get('claim') == unit.get('grade') and payload.get('cert') == unit.get('cert') and isinstance(reservation, list) and reservation and reservation[0] == payload.get('id'))
                        product = unit.get('name', '')
                        if index == 57:
                            ok = ok and '찰보리빵' in product and '12입' in product
                        if index == 62:
                            ok = ok and '배추김치' in product and '총각김치' not in product and '2kg' in product
                        if index == 99:
                            ok = ok and '907g' in product and '1통' in product
                        if index == 108:
                            expected_hours = 16.4 - (time.time() - ts) / 3600
                            ok = ok and '찌개용' in product and '1kg' in product and unit.get('grade') == 'B' and price == 8068 and hours is not None and abs(hours - expected_hours) <= 0.2
                        counts[name]['right' if ok else 'wrong'] += 1
                    row[name] = {'payload': payload, 'ok': ok, 'reply': reply.get('reply')}
                except Exception as error:
                    row[name] = {'error': str(error)}
                    errors.append({'index': index, 'variant': name, 'error': str(error)})
            rows.append(row)
    save('test_compare_signing.json', rows)
    return {'lines': len(rows), **counts, 'errors': errors, 's31': next((row for row in rows if row['index'] == 108), None)}
