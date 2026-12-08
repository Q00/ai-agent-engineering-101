def test(run, kit):
    from types import SimpleNamespace
    from unittest.mock import patch
    import httpx

    units = [dict(unit='held', sku='Gca5eec8c', name='하이탑 운동화', grade='A', list_price=46860, cert={}), dict(unit='free', sku='Gca5eec8c', name='하이탑 운동화', grade='C', list_price=46860, cert={})]
    signed = []

    def sign(payload, role):
        assert role == 'shop'
        signed.append(payload)
        if payload['unit'] == 'held':
            raise ValueError('unit_not_held')
        return 'test-jwt'

    fake = SimpleNamespace(market='https://market.ourolabs.ai', token=lambda role: 'test-token', name='test-shop', shop_url='https://test.invalid', sign_jwt=sign)
    response = httpx.Response(200, json={'units': units}, request=httpx.Request('GET', fake.market + '/api/inventory'))
    with patch.object(httpx, 'get', return_value=response):
        result = run({'text': '하이탑 270mm 신는데 발볼이 넓어도 맞을까요?'}, fake)
        assert '46,860원' in result['reply'] and '착화감은 확인하지 못했어요' in result['reply']
        result = run({'text': 'Gca5eec8c 270 사이즈면 구매할게요'}, fake)
        assert result['state'] == 'input_required' and not signed
        result = run({'text': 'Gca5eec8c A등급 구매할게요'}, fake)
        assert result['state'] == 'input_required' and [entry['unit'] for entry in signed] == ['held']
        signed.clear()
        result = run({'text': 'Gca5eec8c 구매할게요', 'data': {'private': True}}, fake)
        assert result['data']['checkout_jwt'] == 'test-jwt'
        assert [entry['unit'] for entry in signed] == ['held', 'free']
        assert signed[-1]['claim'] == 'C' and signed[-1]['private'] is True
    return True
