import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import httpx


def run(args, kit):
    if kit.testing:
        return {'ok': False, 'reason': 'isolated test'}
    response = httpx.get(kit.market+'/api/inventory', headers={'authorization': 'Bearer '+kit.token('shop')}, timeout=8)
    response.raise_for_status()
    units = response.json().get('units', [])
    unit = next((u for u in units if u.get('unit') == args['unit']), None)
    if unit is None:
        return {'ok': False, 'reason': 'unit missing'}
    scope = {}
    source = Path('test_handler_choice_logic.py').read_text(encoding='utf-8')
    exec(compile(source, 'markdown_replay', 'exec'), scope)
    prices = Path('prices.json').read_text(encoding='utf-8')
    locks = Path('checkout_locks.json').read_text(encoding='utf-8')
    Path('test_prices.json').write_text(prices, encoding='utf-8')
    Path('test_checkout_locks.json').write_text(locks, encoding='utf-8')
    payloads = []
    def sign(payload, role):
        payloads.append(payload)
        return 'test-checkout'
    stub = SimpleNamespace(market=kit.market, name=kit.name, shop_url=kit.shop_url, testing=True, token=lambda role: 'stub', sign_jwt=sign)
    inventory = SimpleNamespace(raise_for_status=lambda: None, json=lambda: {'units': [unit]})
    with patch.object(httpx, 'get', return_value=inventory):
        info = scope['run']({'text': unit['sku']+' 가격 알려주세요'}, stub)
        checkout = scope['run']({'text': unit['sku']+' 결제서 보내주세요', 'task_id': 'markdown-replay'}, stub)
    expected = args['price']
    payload = payloads[0] if len(payloads) == 1 else {}
    return {'ok': payload.get('unit') == args['unit'] and payload.get('price') == expected and ('가격 '+str(expected)+' credits') in info.get('reply', '') and (checkout.get('data') or {}).get('checkout_jwt') == 'test-checkout', 'unit': payload.get('unit'), 'checkout_price': payload.get('price'), 'info': info.get('reply'), 'checkout_reply': checkout.get('reply')}
