def test(run, kit):
    import time
    jwt = 'eyJhbGciOiJFUzI1NksifQ.eyJza3UiOiJHMSIsInByaWNlIjoxfQ.c2lnbmF0dXJlLXNpZ25hdHVyZQ'
    me = kit.name or 'kcwarni-mart'
    board = [
        {'name': 'SUNGJINHO', 'card': {'url': 'https://a-b-c.trycloudflare.com'}, 'alive': True},
        {'name': me, 'card': {'url': 'https://our-shop.trycloudflare.com'}},
        {'name': 'Hermes Shop', 'card': {'url': 'https://shop.hermes-market.shop'}},
        {'name': '골목상회', 'card': {'url': 'https://market.ourolabs.ai/shop/golmok'}},
        {'name': 'mart-one', 'card': {'url': 'https://one.ngrok-free.dev'}},
        {'name': 'mart-two', 'card': {'url': 'https://two.ngrok-free.dev'}},
        {'name': 'plain', 'card': {'url': 'http://plain.example.com'}},
    ]
    task10 = {'jsonrpc': '2.0', 'id': 1, 'result': {'task': {'id': 't1', 'status': {'state': 'TASK_STATE_INPUT_REQUIRED',
              'message': {'parts': [{'text': '계란 20구 있어요. 8,900크레딧입니다. 결제서: ' + jwt}]}},
              'artifacts': [{'parts': [{'data': {'sku': 'G1', 'price': 8900, 'checkout_jwt': jwt}}]}]}}}
    msg03 = {'jsonrpc': '2.0', 'id': 1, 'result': {'kind': 'message', 'parts': [{'kind': 'text', 'text': '계란은 없어요'}]}}
    reps = {'https://a-b-c.trycloudflare.com': {'json': task10},
            'https://shop.hermes-market.shop': {'json': msg03, 'only': 'message/send'},
            'https://market.ourolabs.ai/shop/golmok': 'timeout'}
    base = {'test_board': board, 'test_replies': reps, 'test_state': {}}
    # 1 one shop by name (case and spaces ignored): A2A 1.0 answer, the checkout dropped everywhere, marked as a claim
    r = run(dict(base, shops=['sungjinho'], question='계란 20구 있나요? 값도 알려 주세요.'), kit)
    x = r['results'][0]
    assert x['shop'] == 'SUNGJINHO' and x['state'] == 'input_required', r
    assert '8,900' in x['claim'] and jwt not in x['claim'] and '[결제서 생략]' in x['claim'], x
    assert x['data'] == [{'sku': 'G1', 'price': 8900}] and x['checkout_dropped'] == 2 and x['note'].startswith('주장'), x
    assert jwt not in str(r) and '주장' in r['note'] and r['left_this_hour'] == 11, r
    # 2 a shop that serves only A2A 0.3 (message/send): the second try answers
    r = run(dict(base, shops=['Hermes Shop'], question='계란 있나요?'), kit)
    assert r['results'][0]['claim'] == '계란은 없어요' and r['results'][0]['state'] == 'message', r
    # 3 our own shop is never asked; unknown, ambiguous and non-https targets are refused without a call
    r = run(dict(base, shops=[me, 'nobody', 'mart', 'plain'], question='q'), kit)
    errs = [y.get('error') for y in r['results']]
    assert errs == ['own_shop', 'not_in_directory', 'ambiguous', 'no_https_url'] and r['left_this_hour'] == 12, r
    r = run(dict(base, shops=['https://our-shop.trycloudflare.com'], question='q'), kit)
    assert r['results'][0]['error'] == 'own_shop', r
    # 4 by Agent Card URL; a shop that does not answer in time comes back as timeout
    r = run(dict(base, shops=['https://market.ourolabs.ai/shop/golmok'], question='q'), kit)
    assert r['results'][0]['shop'] == '골목상회' and r['results'][0]['error'] == 'timeout', r
    # 5 at most 3 shops a call; 12 asks an hour; 4 to the same shop an hour
    r = run(dict(base, shops=['SUNGJINHO', 'Hermes Shop', 'mart-one', 'mart-two'], question='q'), kit)
    assert sum(1 for y in r['results'] if y.get('url')) == 3 and r['results'][0]['error'] == 'max_3_shops_per_call', r
    now = time.time()
    full = {'asks': [[now - 60, 'x']] * 12}
    r = run(dict(base, shops=['SUNGJINHO'], question='q', test_state=full), kit)
    assert r['results'][0]['error'] == 'hour_cap_12' and not r['results'][0].get('url'), r
    old = {'asks': [[now - 4000, 'x']] * 12}
    r = run(dict(base, shops=['SUNGJINHO'], question='q', test_state=old), kit)
    assert r['results'][0].get('claim'), r
    same = {'asks': [[now - 60, 'SUNGJINHO']] * 4}
    r = run(dict(base, shops=['SUNGJINHO'], question='q', test_state=same), kit)
    assert r['results'][0]['error'] == 'shop_hour_cap_4', r
    # 6 no question or no shop: nothing is sent
    assert run(dict(base, shops=['SUNGJINHO'], question='  '), kit)['error'] == 'empty_question'
    assert run(dict(base, question='q'), kit)['error'] == 'no_shop'
    return True
