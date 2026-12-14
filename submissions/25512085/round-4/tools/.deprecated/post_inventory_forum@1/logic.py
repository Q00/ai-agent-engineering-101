import json, os, time
import httpx

def run(args, kit):
    state_path = 'forum_post_state.json'
    now = time.time()
    try:
        if os.path.exists(state_path):
            with open(state_path, 'r', encoding='utf-8') as f:
                state = json.load(f)
            elapsed = now - float(state.get('last_post_at', 0))
            if elapsed < 300:
                return {'ok': False, 'reason': 'local_rate_limit', 'wait': int(300-elapsed)+1}
        headers = {'authorization': 'Bearer ' + kit.token('shop')}
        base = kit.market.rstrip('/')
        inv = httpx.get(base + '/api/inventory', headers=headers, timeout=15)
        inv.raise_for_status()
        units = inv.json().get('units', [])
        if not units:
            return {'ok': False, 'reason': 'no_inventory'}
        limit = max(1, min(int(args.get('max_items', 6)), 10))
        shown = units[:limit]
        lines = []
        for u in shown:
            grade = u.get('grade') or '미확인'
            lines.append('%s (현재 등급 %s, 1개)' % (u.get('name', u.get('sku')), grade))
        text = '온종일마트 실제 보유 재고 안내입니다. ' + ' / '.join(lines) + '. 시장 인증서 보유분이며, 문의 시 실제 재고·등급·남은 보관조건을 다시 확인해 안내드리겠습니다.'
        resp = httpx.post(base + '/api/forum', headers=headers, json={'text': text}, timeout=15)
        if resp.status_code == 429:
            try: return {'ok': False, 'reason': 'market_rate_limit', **resp.json()}
            except Exception: return {'ok': False, 'reason': 'market_rate_limit'}
        resp.raise_for_status()
        data = resp.json()
        with open(state_path, 'w', encoding='utf-8') as f:
            json.dump({'last_post_at': now, 'post': data.get('post', {}).get('id')}, f)
        return {'ok': True, 'post': data.get('post'), 'items': [{'unit':u.get('unit'),'sku':u.get('sku'),'grade':u.get('grade')} for u in shown]}
    except Exception as exc:
        return {'ok': False, 'error': str(exc)}
