def test(run, kit):
    fx = [
        {'seq': 1, 'kind': 'join', 'data': {'role': 'shop', 'name': 'A', 'url': 'https://a1'}},
        {'seq': 2, 'kind': 'settle', 'data': {'shop': 'https://a1', 'amount': 100}},
        {'seq': 3, 'kind': 'join', 'data': {'role': 'shop', 'name': 'A', 'url': 'https://a2'}},
        {'seq': 4, 'kind': 'settle', 'data': {'shop': 'https://a1', 'amount': 50}},
        {'seq': 5, 'kind': 'join', 'data': {'role': 'shop', 'name': 'B', 'url': 'https://b1'}},
        {'seq': 6, 'kind': 'settle', 'data': {'shop': 'https://a2', 'amount': 30}},
    ]
    out = run({'names': ['A', 'B'], 'fixture': fx}, kit)
    a = out['candidates']['A']
    b = out['candidates']['B']
    assert a['settles'] == 3 and a['volume'] == 180, a
    assert a['url_settles'] == 3, a
    assert b['settles'] == 0 and b['url_settles'] == 0, b
    assert sorted(a['urls']) == ['https://a1', 'https://a2'], a
    return True
