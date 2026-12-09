import time
from unittest.mock import Mock, patch


def test(run, kit):
    for text in ('G0467ce40 사이즈 문의합니다 구매하고 싶어요', 'G0467ce40 얼마예요?', 'G0467ce4 구매할게요', 'G0467ce40 구매할게요?', 'G0467ce40 B등급 22,90원에 구매할게요', '네, 그 조건으로 살게요'):
        assert run({'text': text}, kit) == {'defer': True}
    assert run({'data': {'checkout': True, 'sku': 'G0467ce40', 'qty': 2}}, kit) == {'defer': True}
    fake_kit = Mock(market='https://market.ourolabs.ai', shop_url='https://example.com')
    fake_kit.name = 'test-shop'
    fake_kit.token.return_value = 'test-token'
    fake_kit.sign_jwt.return_value = 'test-jwt'
    rice = {'sku': 'G0467ce40', 'grade': 'B', 'unit': 'u-rice', 'cert': {}, 'list_price': 22900, 'expires_at': int(time.time()) + 86400}
    with patch('httpx.get') as get:
        get.return_value.json.return_value = {'units': [dict(rice, grade='A', list_price=23900, unit='u-premium'), rice]}
        result = run({'text': 'G0467ce40 B등급 22,900원에 구매할게요.', 'task_id': 'buyer-task'}, fake_kit)
        assert result['data'] == {'checkout_jwt': 'test-jwt'}
        assert result['state'] == 'completed'
        assert '소비기한' in result['reply']
        payload = fake_kit.sign_jwt.call_args.args[0]
        assert (payload['unit'], payload['claim'], payload['price'], payload['task']) == ('u-rice', 'B', 22900, 'buyer-task')
        result = run({'text': 'G0467ce40 구매할게요.'}, fake_kit)
        assert result['state'] == 'completed'
        assert fake_kit.sign_jwt.call_args.args[0]['claim'] == 'A'
        result = run({'data': {'checkout': True, 'sku': 'G0467ce40', 'grade': 'B', 'unit': 'u-rice', 'price': 22900, 'private': True}}, fake_kit)
        assert result['state'] == 'completed'
        assert fake_kit.sign_jwt.call_args.args[0]['private'] is True
        fake_kit.sign_jwt.reset_mock()
        for args in (
            {'text': 'G0467ce40 B급 22,000원에 구매할게요.'},
            {'text': 'G0467ce40 C급 22,900원에 구매할게요.'},
            {'text': 'G0467ce40 B급 22,900원에 구매할게요.', 'data': {'grade': 'A'}},
            {'data': {'checkout': True, 'sku': 'G0467ce40', 'unit': 'u-other'}},
        ):
            assert run(args, fake_kit) == {'defer': True}
        fake_kit.sign_jwt.assert_not_called()
        get.return_value.json.return_value = {'units': [dict(rice, expires_at=int(time.time()) + 1800)]}
        assert run({'text': 'G0467ce40 B급 22,900원에 구매할게요.'}, fake_kit) == {'defer': True}
        fake_kit.sign_jwt.assert_not_called()
