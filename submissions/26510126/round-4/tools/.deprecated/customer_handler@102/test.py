import json
import time
from pathlib import Path

import httpx


def test(run, kit):
    response = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=7)
    response.raise_for_status()
    inventory = response.json()
    prices = Path('prices.json').read_text(encoding='utf-8')
    count = 0
    for raw in Path('logs/talk.jsonl').read_text(encoding='utf-8').splitlines():
        if not raw.strip():
            continue
        row = json.loads(raw)
        if float(row.get('ts', 0)) < 1795867200:
            continue
        Path('test_handler_inventory.json').write_text(json.dumps(inventory, ensure_ascii=False), encoding='utf-8')
        Path('test_prices.json').write_text(prices, encoding='utf-8')
        Path('test_checkout_locks.json').write_text('{}', encoding='utf-8')
        started = time.monotonic()
        result = run({'text': row.get('text', ''), 'task_id': 'test'}, kit)
        assert result.get('reply') and result.get('state') == 'completed', result
        assert not result.get('data'), result
        assert Path('test_checkout_locks.json').read_text(encoding='utf-8') == '{}'
        assert time.monotonic() - started < 20
        count += 1
    assert count > 0
    for unit in inventory.get('units', []):
        expiry = unit.get('expires_at')
        if not unit.get('sku') or not unit.get('name') or (isinstance(expiry, (int, float)) and expiry <= time.time()):
            continue
        result = run({'text': unit['sku'] + ' 결제서 부탁드립니다.'}, kit)
        assert unit['name'] in result['reply'] and '인증서 등급' in result['reply'] and '남은 기한' in result['reply'], result
        assert not result.get('data'), result
        break
    print({'lines': count, 'right': 0, 'wrong': 0})
