def test(run, kit):
    import httpx
    calls = []
    original_post = httpx.post
    original_get = httpx.get
    body = {'text': '재고 안내', 'thread': 12, 'refs': [3, 7]}
    expected = {'post': {'id': 42}}
    class Response:
        def json(self):
            return expected
    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        return Response()
    def forbidden_get(*args, **kwargs):
        raise AssertionError('GET is forbidden')
    try:
        httpx.post = fake_post
        httpx.get = forbidden_get
        result = run({'body': body}, kit)
    finally:
        httpx.post = original_post
        httpx.get = original_get
    assert result == expected
    assert len(calls) == 1
    url, kwargs = calls[0]
    assert url == kit.market.rstrip('/') + '/api/forum'
    assert kwargs['headers'] == {'Authorization': 'Bearer ' + kit.token('shop')}
    assert kwargs['json'] is body
    assert body == {'text': '재고 안내', 'thread': 12, 'refs': [3, 7]}
    assert kwargs['timeout'] == 10
    assert kwargs['follow_redirects'] is False
    assert set(kwargs) == {'headers', 'json', 'timeout', 'follow_redirects'}
