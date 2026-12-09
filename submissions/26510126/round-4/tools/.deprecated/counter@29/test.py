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
    unit = {'sku': 'Gca5eec8c', 'grade': 'B', 'list_price': 46860, 'cost': 22222, 'cert': {'cert': {'grade': 'A'}}}
    request = httpx.Request('GET', fake.market + '/api/inventory')
    response = httpx.Response(200, request=request, json={'units': [dict(unit, unit='held-unit'), dict(unit, unit='free-unit')]})
    with patch.object(httpx, 'get', return_value=response) as get_inventory:
        assert run({'text': '사이즈가 맞으면 구매할게요.'}, fake)['defer'] is True
        assert run({'data': {'checkout': True, 'sku': 'bad'}}, fake)['defer'] is True
        get_inventory.assert_not_called()
        inquiry = run({'text': 'Gca5eec8c 남성 270 재고와 상태·등급, 가격, 결제서 표시 알려주세요.'}, fake)
        assert inquiry['state'] == 'completed' and 'data' not in inquiry
        assert all(value in inquiry['reply'] for value in ('B급 2켤레', '46,860원', '270mm', '확인할 수 없어요', '상품 코드'))
        assert '22222' not in str(inquiry) and '22,222' not in str(inquiry)
        assert run({'text': 'Gca5eec8c B등급 45,000원에 구매할게요.'}, fake)['defer'] is True
        assert fake.attempts == []
        result = run({'text': 'Gca5eec8c B등급 46,860원에 구매할게요.', 'task_id': 'test-task', 'data': {'private': True}}, fake)
        assert result['state'] == 'completed'
        assert result['data']['checkout_jwt'] == 'test-checkout'
        assert [attempt['unit'] for attempt in fake.attempts] == ['held-unit', 'free-unit']
        payload = fake.attempts[-1]
        assert payload['item'] == 'Gca5eec8c' and payload['claim'] == 'B' and payload['price'] == 46860
        assert payload['task'] == 'test-task' and payload['private'] is True
        assert payload['warranty_hours'] == 0
    with patch.object(httpx, 'get', return_value=httpx.Response(200, request=request, json={'units': []})):
        assert '현재 시장 재고 기록에 없습니다' in run({'text': 'Gca5eec8c 재고 있나요?'}, fake)['reply']
    with patch.object(httpx, 'get', side_effect=httpx.ReadTimeout('test')):
        assert run({'text': 'Gca5eec8c 재고 있나요?'}, fake)['defer'] is True
