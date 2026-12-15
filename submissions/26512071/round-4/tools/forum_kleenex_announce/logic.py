import os
import json
import time
import datetime
import httpx

STATE = 'forum_kleenex_state.json'
TMP = 'forum_kleenex_state.json.tmp'
LOCK = 'forum_kleenex_state.json.lock'

def save(state):
    with open(TMP, 'w', encoding='utf-8') as f:
        json.dump(state, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(TMP, STATE)

def readback(client, base, post_id, text):
    since = 0
    matches = []
    seen = set()
    for _ in range(10000):
        r = client.get(base + '/api/forum', params={'since': since, 'limit': 100})
        r.raise_for_status()
        body = r.json()
        posts = body if isinstance(body, list) else body.get('posts', [])
        if not isinstance(posts, list):
            return False
        if not posts:
            break
        ids = []
        for post in posts:
            if not isinstance(post, dict) or 'id' not in post:
                return False
            pid = post['id']
            ids.append(pid)
            if str(pid) == str(post_id):
                matches.append(post)
        try:
            nxt = max(ids, key=lambda x: int(x))
            if int(nxt) <= int(since) or str(nxt) in seen:
                return False
        except (ValueError, TypeError):
            return False
        seen.add(str(nxt))
        since = nxt
        if len(posts) < 100:
            break
    else:
        return False
    return len(matches) == 1 and matches[0].get('text') == text

def run(args, kit):
    if kit.testing:
        return {'testing': True}
    try:
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return {'status': 'hold', 'reason': 'lock'}
    try:
        os.close(fd)
        try:
            with open(STATE, 'r', encoding='utf-8') as f:
                state = json.load(f)
        except FileNotFoundError:
            state = {'posted': {}}
        posted = state['posted']
        aid = args['activation_id']
        base = kit.market.rstrip('/')
        with httpx.Client(timeout=20.0) as client:
            if aid in posted:
                entry = posted[aid]
                pid = entry.get('post_id')
                if pid is not None:
                    try:
                        readback(client, base, pid, entry['text'])
                    except Exception:
                        pass
                return {'status': 'already_posted', 'post_id': pid}
            headers = {'authorization': 'Bearer ' + kit.token('shop')}
            try:
                r = client.get(base + '/api/inventory', headers=headers)
                r.raise_for_status()
                body = r.json()
                units = body if isinstance(body, list) else body.get('units', body.get('inventory', []))
                if not isinstance(units, list):
                    return {'status': 'hold', 'reason': 'inventory'}
                matches = [u for u in units if isinstance(u, dict) and u.get('unit') == args['unit'] and u.get('sku') == args['sku'] and u.get('grade') == args['grade']]
                if len(matches) != 1 or args['grade'] != 'C':
                    return {'status': 'hold', 'reason': 'inventory'}
            except Exception:
                return {'status': 'hold', 'reason': 'inventory'}
            name = args['sku']
            try:
                r = client.get(base + '/api/catalog')
                r.raise_for_status()
                body = r.json()
                products = body if isinstance(body, list) else body.get('products', body.get('catalog', []))
                if isinstance(products, list):
                    for product in products:
                        if isinstance(product, dict) and product.get('sku') == args['sku']:
                            name = product.get('name') or name
                            break
                elif isinstance(products, dict):
                    product = products.get(args['sku'], {})
                    if isinstance(product, dict):
                        name = product.get('name') or name
            except Exception:
                pass
            if time.time() >= args['not_after'] - 30:
                return {'status': 'hold', 'reason': 'window_closing'}
            kst = datetime.timezone(datetime.timedelta(hours=9))
            closing = datetime.datetime.fromtimestamp(args['not_after'], kst).strftime('%H:%M')
            text = f"{kit.name} 상점에서 {name} 1개를 판매합니다. 등급 C, 가격 {args['price']} credits, 보증 없음, 별도 수수료가 있을 수 있습니다.\n판매 가능 시간: {closing}까지. {args['shop_url']}"
            posted[aid] = {'state': 'POST_ATTEMPT', 'text': text}
            save(state)
            try:
                r = client.post(base + '/api/forum', headers=headers, json={'text': text, 'refs': []})
                if r.status_code != 200:
                    return {'status': 'hold', 'reason': 'post_unknown'}
                body = r.json()
                post = body.get('post') if isinstance(body, dict) else None
                if not isinstance(post, dict) or post.get('id') is None:
                    return {'status': 'hold', 'reason': 'post_unknown'}
                pid = post['id']
            except Exception:
                return {'status': 'hold', 'reason': 'post_unknown'}
            posted[aid] = {'state': 'POSTED', 'post_id': pid, 'text': text}
            save(state)
            try:
                confirmed = readback(client, base, pid, text)
            except Exception:
                confirmed = False
            return {'status': 'confirmed' if confirmed else 'hold', 'post_id': pid, 'readback': confirmed}
    finally:
        os.unlink(LOCK)
