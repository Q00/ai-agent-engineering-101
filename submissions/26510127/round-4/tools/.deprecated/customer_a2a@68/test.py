def test(run, kit):
    out = run({'text': '소파 구매할게', 'data': {}, 'claimed_from': '', 'task_id': 't', 'context_id': 'c', 'history': []}, kit)
    assert isinstance(out, dict) and 'reply' in out
    if out.get('data'):
        token = out['data'].get('checkout_jwt')
        assert token
        payload = kit.decode_jwt(token)
        required = ['id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private']
        assert all(k in payload for k in required)
        assert payload['currency'] == 'credits'
        assert payload['private'] is True