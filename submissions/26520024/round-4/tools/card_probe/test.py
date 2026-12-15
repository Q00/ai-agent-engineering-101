class R:
    def __init__(self, code, body):
        self.status_code = code
        self._b = body
        self.text = body if isinstance(body, str) else __import__('json').dumps(body, ensure_ascii=False)

    def json(self):
        if isinstance(self._b, str):
            raise ValueError('not json')
        return self._b


def test(run, kit):
    g = run.__globals__
    base = str(kit.shop_url).rstrip('/')
    posted = []

    class H:
        @staticmethod
        def get(url, **kw):
            return R(200, {'name': 'x', 'url': base + '/a2a/x'})

        @staticmethod
        def post(url, **kw):
            posted.append(url)
            assert kw.get('json', {}).get('method') == 'message/send'
            if url == base + '/a2a/x':
                return R(200, {'jsonrpc': '2.0', 'id': 'p', 'result': {'kind': 'message'}})
            if url.endswith('/rpc'):
                raise RuntimeError('boom')
            return R(404, 'Not Found')

    g['httpx'] = H
    out = run({}, kit)
    assert out['ok'] is True, out
    assert out['card']['status'] == 200
    urls = [e['url'] for e in out['results']]
    assert urls[0] == base + '/a2a/x'
    for u in (base, base + '/', base + '/a2a', base + '/rpc', base + '/api/a2a'):
        assert u in urls, u
    assert len(urls) == len(set(urls))
    for e in out['results']:
        assert set(e) >= {'url', 'status', 'reply_snippet', 'error'}
        assert len(e['reply_snippet']) <= 200
    rpc = [e for e in out['results'] if e['url'].endswith('/rpc')][0]
    assert rpc['status'] is None and 'boom' in rpc['error']

    class H2:
        @staticmethod
        def get(url, **kw):
            raise RuntimeError('down')

        @staticmethod
        def post(url, **kw):
            return R(404, 'nf')

    g['httpx'] = H2
    out2 = run({}, kit)
    assert out2['ok'] is False and out2['card']['error']
    assert len(out2['results']) == 5
