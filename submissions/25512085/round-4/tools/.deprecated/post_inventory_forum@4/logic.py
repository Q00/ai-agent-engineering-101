import json, os, time
import httpx

def run(args, kit):
    path = 'forum_post_state.json'
    now = time.time()
    base = kit.market.rstrip('/')
    try:
        state = {}
        if os.path.exists(path):
            try:
                with open(path, encoding='utf-8') as f:
                    state = json.load(f)
            except (ValueError, OSError):
                state = {}
        last = state.get('last_post_at')
        if last is not None:
            wait = 300 - (now - float(last))
            if wait > 0:
                return {'ok': False, 'reason': 'local_rate_limit', 'wait': int(wait) + 1}
        headers = {'Authorization': 'Bearer ' + kit.token('shop')}
        inv = httpx.get(base + '/api/inventory', headers=headers, timeout=15)
        if inv.status_code != 200:
            return {'ok': False, 'stage': 'inventory', 'status': inv.status_code, 'body': inv.text[:500]}
        try:
            units = inv.json().get('units', [])
        except Exception as exc:
            return {'ok': False, 'stage': 'inventory_json', 'error': str(exc), 'body': inv.text[:500]}
        if not units:
            return {'ok': False, 'reason': 'no_inventory'}
        limit = max(1, min(int(args.get('max_items', 6)), 10))
        shown = units[:limit]
        lines = ['%s (현재 등급 %s, 1개)' % (u.get('name', u.get('sku')), u.get('grade') or '미확인') for u in shown]
        text = '온종일마트 실제 보유 재고 안내입니다. ' + ' / '.join(lines) + '. 시장 인증서 보유분이며, 문의 시 실제 재고·등급·남은 보관조건을 다시 확인해 안내드리겠습니다.'
        res = httpx.post(base + '/api/forum', headers=headers, json={'text': text}, timeout=15)
        if res.status_code != 200:
            return {'ok': False, 'stage': 'forum_post', 'status': res.status_code, 'body': res.text[:500]}
        try:
            data = res.json()
        except Exception as exc:
            return {'ok': False, 'stage': 'forum_json', 'error': str(exc), 'body': res.text[:500]}
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'last_post_at': now, 'post': data.get('post', {}).get('id')}, f)
        os.replace(tmp, path)
        return {'ok': True, 'post': data.get('post'), 'items': [{'unit': u.get('unit'), 'sku': u.get('sku'), 'grade': u.get('grade')} for u in shown]}
    except Exception as exc:
        return {'ok': False, 'stage': 'unexpected', 'error': str(exc)}
