def test(run, kit):
    class FakeKit:
        market = 'https://market.ourolabs.ai'
        def token(self, role): return role + '-token'
    class Response:
        def __init__(self, value): self.value = value
        def raise_for_status(self): pass
        def json(self): return self.value
    class FakeHTTP:
        def __init__(self): self.calls = []
        def get(self, url, **kw):
            self.calls.append((url, kw))
            if url.endswith('/api/forum'):
                assert kw['params'] == {'role': 'buyer', 'limit': 100}
                assert kw['headers']['authorization'] == 'Bearer buyer-token'
                return Response({'posts': [{'id': 9, 'text': '가' * 4001, 'author': 'x'}]})
            assert url.endswith('/api/catalog')
            assert kw['headers']['authorization'] == 'Bearer shop-token'
            return Response({'products': [{'sku': 's'+str(i), 'name': '사과', 'kind': 'food', 'list_price': i, 'category': '식품', 'secret': 'not projected'} for i in range(7)]})
    fake = FakeHTTP()
    g = run.__globals__
    original = g['httpx']
    g['httpx'] = fake
    try:
        k = FakeKit()
        p = run({'mode':'post','post_id':9}, k)
        assert p['truncated'] is True and len(p['post']['text']) == 4000 and p['post']['author'] == 'x'
        assert run({'mode':'post','post_id':10}, k)['error'] == 'not_found'
        c = run({'mode':'catalog','query':['사과']}, k)
        assert c['total_matches'] == 7 and c['truncated'] is True and len(c['items']) == 5
        assert set(c['items'][0]) == {'sku','name','kind','list_price','category'}
        assert run({'mode':'catalog','query':['a']*6}, k)['error'] == 'invalid_query'
    finally:
        g['httpx'] = original
