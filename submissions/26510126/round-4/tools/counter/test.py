from unittest.mock import patch

import httpx


def test(run, kit):
    class CheckoutKit:
        market = 'https://market.ourolabs.ai'
        name = 'test-shop'
        shop_url = 'https://example.invalid'

        def __init__(self):
            self.attempts = []

        def token(self, role):
            assert role == 'shop'
            return 'test-token'

        def sign_jwt(self, payload, role):
            assert role == 'shop'
            self.attempts.append(payload)
            if payload['unit'] == 'held-unit':
                raise ValueError('unit is held')
            return 'test-checkout'

    fake = CheckoutKit()
    unit = {'sku': 'Gca5eec8c', 'grade': 'B', 'list_price': 46860, 'cert': {'cert': {'grade': 'A'}}}
    response = httpx.Response(200, request=httpx.Request('GET', fake.market + '/api/inventory'), json={'units': [dict(unit, unit='held-unit'), dict(unit, unit='free-unit')]})
    with patch.object(httpx, 'get', return_value=response) as get_inventory:
        assert run({'text': '사이즈가 맞으면 구매할게요.'}, fake)['defer'] is True
        assert run({'data': {'checkout': True, 'sku': 'bad'}}, fake)['defer'] is True
        get_inventory.assert_not_called()
        assert run({'text': 'Gca5eec8c B등급 45,000원에 구매할게요.'}, fake)['defer'] is True
        assert fake.attempts == []
        result = run({'text': 'Gca5eec8c B등급 46,860원에 구매할게요.', 'task_id': 'test-task', 'data': {'private': True}}, fake)
        assert result['state'] == 'completed'
        assert result['data']['checkout_jwt'] == 'test-checkout'
        assert [attempt['unit'] for attempt in fake.attempts] == ['held-unit', 'free-unit']
        payload = fake.attempts[-1]
        assert payload['claim'] == 'B' and payload['price'] == 46860
        assert payload['task'] == 'test-task' and payload['private'] is True
        assert payload['warranty_hours'] == 0
