def test(run, kit):
    from unittest.mock import patch
    x = run({}, kit)
    assert x['status'] == 200
    with patch('httpx.get', side_effect=AssertionError('must not call')):
        for p in ['/api/orders', '/api/orders?x=1', '/api/results']:
            assert run({'path': p}, kit)['error'] == 'buyer_post_only'
        assert run({'path': '//evil.example/'}, kit)['error'] == 'invalid_path'
    class Response:
        status_code = 405
        text = 'Method Not Allowed'
        headers = {'allow': 'POST'}
    with patch('httpx.get', return_value=Response()):
        x = run({'path': '/api/other'}, kit)
        assert x['error'] == 'method_not_allowed' and x['allow'] == 'POST'
