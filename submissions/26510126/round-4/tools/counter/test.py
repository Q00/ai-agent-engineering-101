from types import SimpleNamespace
from unittest.mock import Mock, patch


def test(run, kit):
    regular = {'sku': 'G12345678', 'grade': 'B', 'list_price': 46860, 'unit': 'u', 'cert': {}}
    shoe = dict(regular, sku='Gca5eec8c', grade='C', unit='shoe')
    pork = {'sku': 'G97c3d80d', 'grade': 'C', 'list_price': 15900, 'unit': 'u-984dd44b8fc1', 'cert': {}, 'expires_at': 1797235869}
    other_pork = dict(pork, unit='other-unit')
    response = Mock()
    response.json.return_value = {'units': [regular, other_pork, pork, shoe]}
    sign = Mock(return_value='jwt')
    fake_kit = SimpleNamespace(market='https://market.ourolabs.ai', name='shop', shop_url='https://example.invalid', token=lambda role: 'x', sign_jwt=sign)
    discount_request = {'text': 'G97c3d80d C 9,900원 구매'}
    with patch('httpx.get', return_value=response), patch('time.time', return_value=1797230100) as clock:
        assert run({'text': '물건 있나요?'}, fake_kit)['defer']
        assert run({'data': {'checkout': True, 'sku': regular['sku'], 'grade': 'B', 'price': 46860}}, fake_kit)['data']['checkout_jwt'] == 'jwt'
        for price in (39900, 46860):
            result = run({'text': f'Gca5eec8c C {price:,}원 구매'}, fake_kit)
            assert result['data']['checkout_jwt'] == 'jwt'
            payload, role = sign.call_args.args
            assert (payload['unit'], payload['item'], payload['price'], payload['claim'], role) == ('shoe', shoe['sku'], price, 'C', 'shop')
        sign.reset_mock()
        assert run({'text': 'Gca5eec8c C 39,899원 구매'}, fake_kit)['defer']
        assert run({'text': 'G12345678 B 39,900원 구매'}, fake_kit)['defer']
        assert run({'text': 'Gca5eec8c B 39,900원 구매'}, fake_kit)['defer']
        sign.assert_not_called()
        result = run(discount_request, fake_kit)
        assert result.get('data', {}).get('checkout_jwt') == 'jwt', result
        payload, role = sign.call_args.args
        assert (payload['unit'], payload['item'], payload['price'], payload['claim'], role) == (pork['unit'], pork['sku'], 9900, 'C', 'shop')
        assert run({'text': 'G97c3d80d C 15,900원 구매'}, fake_kit)['data']['checkout_jwt'] == 'jwt'
        assert sign.call_args.args[0]['unit'] == other_pork['unit']
        assert run({'text': 'G97c3d80d C 9,800원 구매'}, fake_kit)['defer']
        sign.reset_mock()
        response.json.return_value = {'units': [other_pork, dict(pork, expires_at=pork['expires_at'] + 60)]}
        assert run(discount_request, fake_kit)['defer']
        sign.assert_not_called()
        updated_unit = dict(pork, sku='G87654321')
        response.json.return_value = {'units': [updated_unit]}
        assert run(discount_request, fake_kit)['defer']
        assert run({'text': 'G87654321 C 9,900원 구매'}, fake_kit)['data']['checkout_jwt'] == 'jwt'
        assert sign.call_args.args[0]['item'] == updated_unit['sku']
        response.json.return_value = {'units': [pork]}
        clock.return_value = pork['expires_at'] - 3600
        assert run(discount_request, fake_kit)['defer']
