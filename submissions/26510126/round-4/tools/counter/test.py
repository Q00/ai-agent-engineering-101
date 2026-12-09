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
    sku = 'G1234abcd'
    name = '신발 bb화 하이탑운동화 농구화 면신발 패션운동화'
    unit = {'sku': sku, 'name': name, 'grade': 'B', 'list_price': 46860, 'cost': 22222, 'cert': {'cert': {'grade': 'A'}}}
    units = [dict(unit, unit='held-unit'), dict(unit, unit='free-unit'), dict(unit, unit='expired-unit', expires_at=1)]
    request = httpx.Request('GET', fake.market + '/api/inventory')
    response = httpx.Response(200, request=request, json={'units': units})
    with patch.object(httpx, 'get', return_value=response) as get_inventory:
        assert run({'data': {'checkout': True, 'sku': 'bad'}}, fake)['defer'] is True
        assert run({'text': f'{sku}와 G00000001 재고 있나요?'}, fake)['defer'] is True
        get_inventory.assert_not_called()
        assert run({'text': '사이즈가 맞으면 구매할게요.'}, fake)['defer'] is True
        for text in (f'{sku} 남성 270 재고 확인 부탁드려요.', f'‘{name}’ 270mm 실내코트용인가요? 조건이 맞으면 결제서도 부탁드립니다.'):
            answer = run({'text': text}, fake)
            assert answer['state'] == 'completed' and 'data' not in answer
            assert all(value in answer['reply'] for value in (sku, 'B급 2개', '46,860원', '사이즈', '상품 코드', '보증은 없어요'))
            assert '22222' not in str(answer) and '22,222' not in str(answer)
        assert '실내코트에 적합한지도 확인되지 않았어요' in answer['reply']
        assert '현재 시장 재고가 없어요' in run({'text': 'G00000001 재고 있나요?'}, fake)['reply']
        assert run({'text': f'{sku} B등급 45,000원에 구매할게요.'}, fake)['defer'] is True
        assert fake.attempts == []
        result = run({'text': f'{sku} B등급 46,860원에 구매할게요.', 'task_id': 'test-task', 'data': {'private': True}}, fake)
        assert result['state'] == 'completed' and result['data']['checkout_jwt'] == 'test-checkout'
        assert [attempt['unit'] for attempt in fake.attempts] == ['held-unit', 'free-unit']
        payload = fake.attempts[-1]
        assert payload['item'] == sku and payload['claim'] == 'B' and payload['price'] == 46860
        assert payload['task'] == 'test-task' and payload['private'] is True and payload['warranty_hours'] == 0
    ambiguous = httpx.Response(200, request=request, json={'units': units + [dict(unit, sku='G00000001')]})
    with patch.object(httpx, 'get', return_value=ambiguous):
        assert run({'text': f'{name} 재고 있나요?'}, fake)['defer'] is True
    with patch.object(httpx, 'get', side_effect=httpx.ReadTimeout('test')):
        assert run({'text': f'{sku} 재고 있나요?'}, fake)['defer'] is True
