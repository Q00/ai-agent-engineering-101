def test(run, kit):
    from types import SimpleNamespace
    import httpx

    units = [dict(unit='held', sku='Gca5eec8c', name='하이탑 운동화', grade='A', list_price=46860, cert={}), dict(unit='free', sku='Gca5eec8c', name='하이탑 운동화', grade='C', list_price=46860, cert={})]
    attempted = []

    def sign(payload, role):
        attempted.append(payload['unit'])
        assert payload['task'] == 'task-1'
        if payload['unit'] == 'held':
            raise ValueError('unit_not_held')
        assert payload['claim'] == 'C'
        return 'test-jwt'

    stub = SimpleNamespace(market='https://market.ourolabs.ai', name='shop', shop_url='https://shop.invalid', token=lambda role: 'test', sign_jwt=sign)
    original = httpx.get
    httpx.get = lambda *args, **kwargs: httpx.Response(200, json={'units': units}, request=httpx.Request('GET', stub.market))
    try:
        result = run({'text': 'Gca5eec8c 240 사이즈 살게요', 'task_id': 'task-1'}, stub)
        assert result['state'] == 'input_required' and not attempted
        result = run({'text': 'G00000000 하이탑 살게요', 'task_id': 'task-1'}, stub)
        assert result['state'] == 'input_required' and not attempted
        result = run({'text': 'Gca5eec8c 2개 살게요', 'task_id': 'task-1'}, stub)
        assert result['state'] == 'input_required' and not attempted
        result = run({'text': 'Gca5eec8c 살게요', 'task_id': 'task-1'}, stub)
        assert result['data'] == {'checkout_jwt': 'test-jwt'}
        assert attempted == ['held', 'free']
    finally:
        httpx.get = original
