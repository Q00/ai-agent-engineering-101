import time, httpx

def run(args, kit):
    args = args or {}
    name = args.get('name') or 'shop_a2a'
    calls = []
    orig = httpx.Client.send
    def send(self, req, *a, **k):
        t = time.time()
        st = None
        try:
            resp = orig(self, req, *a, **k)
            st = resp.status_code
            return resp
        finally:
            calls.append([req.method, str(req.url.path) + ('?' + req.url.query.decode() if req.url.query else ''), round(time.time() - t, 3), st])
    httpx.Client.send = send
    t0 = time.time()
    err = None
    r = None
    try:
        ns = {}
        exec(open('tools/%s/logic.py' % name, encoding='utf-8').read(), ns)
        r = ns['run']({'text': args.get('text') or '쌀 있나요?', 'data': {}, 'claimed_from': args.get('who') or '말투점검', 'task_id': 'tc', 'context_id': 'tc', 'history': []}, kit)
    except Exception as e:
        err = repr(e)[:300]
    finally:
        httpx.Client.send = orig
    tot = round(time.time() - t0, 3)
    rep = (r or {}).get('reply') if isinstance(r, dict) else None
    return {'total_s': tot, 'net_s': round(sum(c[2] for c in calls), 3), 'n_calls': len(calls), 'calls': calls[:40], 'reply': (rep or '')[:160], 'err': err}
