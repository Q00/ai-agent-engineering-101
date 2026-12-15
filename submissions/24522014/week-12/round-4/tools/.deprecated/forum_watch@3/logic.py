import json, time, httpx
BAN = ['돌려드립니다', '전액', '보상', '환불 약속', '사기']

def _load(p, d):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return d

def _save(p, o):
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(o, f, ensure_ascii=False)

def _path(kit):
    return 'forum_watch_test.json' if kit.testing else 'forum_watch.json'

def _posts(kit, since):
    r = httpx.get(kit.market + '/api/forum', params={'since': since, 'limit': 1}, timeout=20)
    d = r.json()
    return d.get('posts', []) if isinstance(d, dict) else d

def run(args, kit):
    op = args.get('op')
    p = _path(kit)
    st = _load(p, {})
    if not isinstance(st, dict):
        st = {}
    st['last_id'] = st.get('last_id', 2900)
    st['last_reply'] = st.get('last_reply', 0)
    if not isinstance(st.get('seen'), dict):
        st['seen'] = {}
    if not isinstance(st.get('replied'), dict):
        st['replied'] = {}
    if op == 'look':
        out = []
        for i in args.get('ids', [])[:10]:
            for q in _posts(kit, int(i) - 1):
                if int(q.get('id', -1)) == int(i) and q.get('author') != kit.name and 'kcwarni' in str(q.get('text', '')):
                    st['seen'][str(i)] = time.time()
                    out.append(q)
        _save(p, st)
        return {'posts': out[:10]}
    if op == 'reply':
        post = str(args.get('post'))
        text = str(args.get('text', ''))
        if not (10 <= len(text) <= 240):
            return {'error': 'length'}
        if any(b in text for b in BAN):
            return {'error': 'banned'}
        if post in st['replied']:
            return {'error': 'already', 'status': st['replied'][post].get('status')}
        if not kit.testing and time.time() - st.get('last_reply', 0) < 300:
            return {'error': 'wait'}
        st['replied'][post] = {'time': time.time(), 'text': text, 'status': 'sending'}
        st['last_reply'] = time.time()
        _save(p, st)
        if kit.testing:
            return {'ok': True, 'test': True}
        r = httpx.post(kit.market + '/api/forum', headers={'authorization': 'Bearer ' + kit.token('shop')}, json={'text': text, 'reply_to': int(post)}, timeout=30)
        ok = r.status_code < 300
        st['replied'][post]['status'] = 'sent' if ok else 'failed'
        _save(p, st)
        return {'ok': ok, 'code': r.status_code}
    return {'error': 'op'}
