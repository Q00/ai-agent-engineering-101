from unittest.mock import Mock, patch


def test(run, kit):
    for text in ('Gca5eec8c 사이즈 문의합니다 구매하고 싶어요', 'Gca5eec8c 얼마예요?', 'Gca5eec8 구매할게요', 'Gca5eec8c 구매할게요?'):
        assert run({'text': text}, kit) == {'defer': True}
    assert run({'data': {'checkout': True, 'sku': 'Gca5eec8c', 'qty': 2}}, kit) == {'defer': True}
    test_kit = Mock(market='https://market.ourolabs.ai', shop_url='https://example.com')
    test_kit.name = 'test-shop'
    test_kit.token.return_value = 'test-token'
    test_kit.sign_jwt.return_value = 'test-jwt'
    with patch('httpx.get') as get:
        get.return_value.json.return_value = {'units': [{'sku': 'Gca5eec8c', 'grade': 'B', 'unit': 'u-test', 'cert': {}, 'list_price': 46860}]}
        for args in ({'text': 'Gca5eec8c 구매할게요.'}, {'data': {'checkout': True, 'sku': 'Gca5eec8c', 'grade': 'B', 'unit': 'u-test', 'private': True}}):
            result = run(args, test_kit)
            assert result.get('state') == 'completed', result
            assert result['data']['checkout_jwt'] == 'test-jwt'
            payload = test_kit.sign_jwt.call_args.args[0]
            assert payload['claim'] == 'B'
            assert payload['price'] == 46860
        assert payload['private'] is True
        assert run({'data': {'checkout': True, 'sku': 'Gca5eec8c', 'unit': 'u-other'}}, test_kit) == {'defer': True}
