def test(run, kit):
    from types import SimpleNamespace
    from unittest.mock import Mock, patch
    import time
    import httpx

    mock_kit = SimpleNamespace(market='https://market.ourolabs.ai', name='shop', shop_url='https://example.com', token=lambda role: 'test', sign_jwt=Mock(return_value='test-jwt'))
    unit = {'sku': 'Gab7c8b3d', 'name': '고구마 간식 묶음', 'grade': 'B', 'list_price': 12900, 'expires_at': time.time() + 8000, 'unit': 'u1', 'cert': 'test-cert'}
    response = httpx.Response(200, json={'units': [unit]}, request=httpx.Request('GET', mock_kit.market + '/api/inventory'))
    with patch('httpx.get', return_value=response):
        assert run({'text': '환불 문의'}, mock_kit) == {'defer': True}
        assert run({'text': '서명이 거절됐어요'}, mock_kit) == {'defer': True}
        result = run({'text': '고구마 간식 묶음 있나요?'}, mock_kit)
        assert result['data']['items'][0]['grade'] == 'B'
        assert 'KST' in result['reply']
        assert run({'text': '치약이랑 칫솔 결제서 주세요'}, mock_kit)['state'] == 'input_required'
        assert run({'text': '고구마 결제서 주세요'}, mock_kit)['state'] == 'input_required'
        mock_kit.sign_jwt.assert_not_called()
        result = run({'text': 'Gab7c8b3d 비공개 결제서 주세요'}, mock_kit)
        assert result['data']['checkout_jwt'] == 'test-jwt'
        assert result['data']['price'] == 7490
        payload, role = mock_kit.sign_jwt.call_args.args
        assert role == 'shop' and payload['claim'] == 'B' and payload['private'] is True
        mock_kit.sign_jwt.side_effect = ValueError('held')
        assert run({'text': '고구마 간식 묶음 살게요'}, mock_kit)['state'] == 'input_required'
