def test(run, kit):
    import time
    from unittest.mock import patch
    import httpx
    import logic

    assert run({'text': '환불 문의'}, kit) == {'defer': True}
    assert logic.price({'sku': 'Gab7c8b3d', 'list_price': 12900}) == 7490
    expiry = time.time() + 7200
    units = [
        {'sku': 'G700ccf38', 'unit': 'one', 'name': '후디스 그릭요거트', 'category': '요거트', 'grade': 'B', 'list_price': 11900, 'expires_at': expiry, 'cert': {}},
        {'sku': 'G560c53f9', 'unit': 'two', 'name': '플레인 요거트', 'category': '요거트', 'grade': 'A', 'list_price': 12900, 'expires_at': expiry, 'cert': {}}
    ]
    response = httpx.Response(200, json={'units': units}, request=httpx.Request('GET', 'https://market.ourolabs.ai/api/inventory'))
    class FakeKit:
        market = 'https://market.ourolabs.ai'
        name = 'test-shop'
        shop_url = 'https://example.com'
        def token(self, role):
            assert role == 'shop'
            return 'test-token'
        def sign_jwt(self, payload, role):
            assert role == 'shop' and payload['claim'] == 'B'
            return 'test-checkout'
    with patch.object(logic.httpx, 'get', return_value=response):
        result = run({'text': '요거트 있나요?'}, FakeKit())
        assert result['state'] == 'input_required'
        assert all(value in result['reply'] for value in ('후디스 그릭요거트', '플레인 요거트', '11,900원', 'B등급', 'KST'))
        result = run({'text': '그릭요거트 구매할게요'}, FakeKit())
        assert result['data']['checkout_jwt'] == 'test-checkout'
        result = run({'text': 'G700ccf38'}, FakeKit())
        assert result['data']['sku'] == 'G700ccf38'
        result = run({'text': 'G00000000 요거트'}, FakeKit())
        assert result['state'] == 'input_required' and 'data' not in result
