import httpx
from unittest.mock import patch


def test(run, kit):
    sku = 'Gca5eec8c'
    for text in ('하이탑', f'{sku} 재고 있나요?', f'{sku} 270mm 구매할게요', f'{sku} 상태 확인 후 구매할게요', f'{sku} 환불 요청', f'{sku} 두 켤레 고장', '하이탑 구매할게요'):
        assert run({'text': text}, kit) == {'defer': True}
    call = {'text': f'{sku} B급 1켤레 구매할게요', 'task_id': 'test-task', 'data': {'private': True}}
    unit = {'sku': sku, 'unit': 'test-unit', 'grade': 'B', 'list_price': 46860, 'cert': {}, 'expires_at': None}
    response = httpx.Response(200, json={'units': [unit]}, request=httpx.Request('GET', kit.market + '/api/inventory'))
    with patch('httpx.get', return_value=response), patch.object(type(kit), 'sign_jwt', return_value='test-checkout') as sign:
        result = run(call, kit)
        assert result['data'] == {'checkout_jwt': 'test-checkout'}
        payload = sign.call_args.args[0]
        assert payload['item'] == sku and payload['claim'] == 'B'
        assert payload['price'] == 46860 and payload['private'] is True
        assert run({'text': f'{sku} A급 구매할게요'}, kit) == {'defer': True}
        assert sign.call_count == 1
