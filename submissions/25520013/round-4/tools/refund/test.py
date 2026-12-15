def test(run, kit):
    ap = [{'id': i, 'buyer': 'b', 'address': '0x' + '1' * 40, 'credits': 10} for i in 'abcdef']
    x = run({'dry': True, 'fixture': {'approved': ap, 'done': [{'id': 'a', 'tx': '0x1'}]}}, kit)
    assert x['count'] == 5 and x['pending'] == ['b', 'c', 'd', 'e']
    assert run({'dry': True, 'fixture': {'approved': ap[:1], 'done': [{'id': 'a', 'tx': None}]}}, kit)['count'] == 0