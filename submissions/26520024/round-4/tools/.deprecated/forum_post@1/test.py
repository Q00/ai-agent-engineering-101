import os
import email.utils


def test(run, kit):
    g = run.__globals__
    path = g['STATE_PATH']
    saved = None
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            saved = f.read()
        os.remove(path)
    clock = {'t': 1795522600}
    posts = []

    class Resp:
        def __init__(self, code, body):
            self.status_code = code
            self._b = body
            self.headers = {'date': email.utils.formatdate(clock['t'], usegmt=True)}
            self.text = str(body)
        def json(self):
            return self._b

    class Client:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get(self, url, **k):
            if 'agent-card' in url:
                return Resp(200, {'skills': [{'id': 'post', 'description': 'POST /api/forum {text}'}]})
            return Resp(200, {'now': clock['t']})
        def post(self, url, json=None, headers=None):
            posts.append((url, json, headers))
            return Resp(200, {'ok': True, 'id': 'p1'})

    class FakeHttpx:
        pass
    FakeHttpx.Client = Client
    orig = g['httpx']
    g['httpx'] = FakeHttpx
    try:
        r = run({'text': '가' * 241}, kit)
        assert r['ok'] is False and 'too long' in r['error'], r
        assert posts == []
        r = run({'text': ''}, kit)
        assert r['ok'] is False
        r = run({'text': '라면 B 22,900→19,900 / 계란 40구 B 21,500→18,900'}, kit)
        assert r['ok'] is True, r
        assert len(posts) == 1 and posts[0][0].endswith('/api/forum'), posts
        assert posts[0][2]['authorization'].startswith('Bearer ')
        assert isinstance(r['now'], int)
        clock['t'] += 600
        r = run({'text': '두 번째 공지'}, kit)
        assert r['ok'] is False and r['error'] == 'rate limited', r
        assert r['wait_seconds'] > 0
        assert len(posts) == 1
        clock['t'] += 1300
        r = run({'text': '세 번째 공지'}, kit)
        assert r['ok'] is True, r
        assert len(posts) == 2
    finally:
        g['httpx'] = orig
        if os.path.exists(path):
            os.remove(path)
        if saved is not None:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(saved)
