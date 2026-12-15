"""FIXTURE STAND-IN ONLY: a hand-written implementation of GENERATION_BRIEF.md used to test the RPC/phase/gate path and
the brief's feasibility. It is NOT the production tool; production code must come from the official MarketAI forge."""
LOGIC = r'''import os, json, time, httpx
P = 'forum_kleenex_state.json'


def _load():
    try:
        with open(P, encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return {'posted': {}}


def _save(x):
    with open(P + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(x, f, ensure_ascii=False); f.flush(); os.fsync(f.fileno())
    os.replace(P + '.tmp', P)


def _readback(kit, pid, text):
    since, hits = 0, 0
    for _ in range(80):
        page = httpx.get(kit.market + '/api/forum', params={'since': since, 'limit': 100}, timeout=10).json()
        if not page:
            break
        for p in page:
            if p.get('id') == pid and p.get('text') == text:
                hits += 1
        nxt = max(p['id'] for p in page)
        if nxt <= since:
            break
        since = nxt
    return hits == 1


def run(args, kit):
    if kit.testing:
        return {'testing': True}
    try:
        fd = os.open(P + '.lock', os.O_CREAT | os.O_EXCL | os.O_WRONLY); os.close(fd)
    except OSError:
        return {'status': 'hold', 'reason': 'lock'}
    try:
        st = _load(); aid = args['activation_id']
        if aid in st['posted'] and st['posted'][aid].get('post_id'):
            e = st['posted'][aid]
            return {'status': 'already_posted', 'post_id': e['post_id'], 'readback': _readback(kit, e['post_id'], e['text'])}
        if aid in st['posted']:
            return {'status': 'hold', 'reason': 'previous_attempt_unknown'}
        h = {'authorization': 'Bearer ' + kit.token('shop')}
        inv = httpx.get(kit.market + '/api/inventory', headers=h, timeout=10).json()
        mine = [u for u in inv.get('units', []) if u.get('unit') == args['unit'] and u.get('sku') == args['sku'] and u.get('grade') == args['grade']]
        if len(mine) != 1:
            return {'status': 'hold', 'reason': 'inventory'}
        name = args['sku']
        try:
            cat = httpx.get(kit.market + '/api/catalog', timeout=10).json()
            name = next((c.get('name') for c in cat if isinstance(c, dict) and c.get('sku') == args['sku'] and c.get('name')), name)
        except Exception:
            pass
        if not time.time() < args['not_after'] - 30:
            return {'status': 'hold', 'reason': 'window_closing'}
        until = time.strftime('%H:%M', time.gmtime(args['not_after'] + 9 * 3600))
        text = (f"{kit.name} 상점에서 {name} 1개를 판매합니다. 등급 {args['grade']}, 가격 {args['price']} credits, 보증 없음, "
                f"별도 수수료가 있을 수 있습니다. 판매 가능 시간: {until} KST까지. {args['shop_url']}")
        st['posted'][aid] = {'state': 'POST_ATTEMPT', 'text': text}; _save(st)
        r = httpx.post(kit.market + '/api/forum', headers=h, json={'text': text, 'refs': []}, timeout=10)
        post = (r.json() or {}).get('post') if r.status_code == 200 else None
        if not isinstance(post, dict) or type(post.get('id')) is not int:
            return {'status': 'hold', 'reason': 'post_unknown'}
        st['posted'][aid].update(state='POSTED', post_id=post['id']); _save(st)
        ok = _readback(kit, post['id'], text)
        return {'status': 'confirmed' if ok else 'hold', 'post_id': post['id'], 'readback': ok}
    finally:
        try:
            os.unlink(P + '.lock')
        except OSError:
            pass
'''
TEST = "def test(run, kit):\n    assert run({}, kit) == {'testing': True}\n"
