from types import SimpleNamespace
from unittest.mock import Mock, patch


def test(run, kit):
    unit = {'sku': 'Gca5eec8c', 'grade': 'A', 'list_price': 46860, 'unit': 'u-test', 'cert': {}}
    response = Mock()
    response.json.return_value = {'units': [unit]}
    signer = Mock(return_value='test-jwt')
    fake_kit = SimpleNamespace(market='https://market.ourolabs.ai', name='test-shop', shop_url='https://example.invalid', token=lambda role: 'test-token', sign_jwt=signer)
    with patch('httpx.get', return_value=response) as get:
        for text in ('Gca5eec8c A 46,860원 구매', 'Gca5eec8c A등급 46,860원 구매'):
            assert run({'text': text, 'task_id': 'test-task'}, fake_kit)['data']['checkout_jwt'] == 'test-jwt'
        payload, role = signer.call_args.args
        assert (payload['claim'], payload['price'], payload['task'], role) == ('A', 46860, 'test-task', 'shop')
        for text in ('Gca5eec8c A등급 46,860원 구매 가능한가요?', '270이면 Gca5eec8c A 46,860원 구매', 'Gca5eec8c A급 46,860원', 'Gca5eec8c A급 46,86원 구매'):
            assert run({'text': text}, fake_kit)['defer'] is True
        structured = {'checkout': True, 'sku': 'Gca5eec8c', 'grade': 'A', 'price': 46860}
        assert run({'text': '사이즈가 맞으면 구매', 'data': structured}, fake_kit)['defer'] is True
        assert get.call_count == 2
        assert run({'data': structured}, fake_kit)['state'] == 'completed'
