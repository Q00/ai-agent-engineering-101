def test(run, kit):
    g = run.__globals__
    saved = []
    g['save_plan'] = lambda p: saved.append(p)

    r = run({}, kit)
    assert r['ok'] is False and not saved

    r = run({'plan': []}, kit)
    assert r['ok'] is True and r['plan'] == [] and saved[-1] == []

    r = run({'plan': [{'sku': 'G1', 'qty': 99}]}, kit)
    assert r['plan'] == [{'sku': 'G1', 'qty': 4}]

    r = run({'plan': [{'sku': 'G%d' % i, 'qty': 1} for i in range(7)]}, kit)
    assert len(r['plan']) == 5

    r = run({'plan': [{'sku': 'X', 'qty': 4}, {'sku': 'X', 'qty': 4}]}, kit)
    assert r['plan'] == [{'sku': 'X', 'qty': 4}]
    assert any(d['reason'] == 'duplicate_merged' for d in r['dropped'])

    r = run({'plan': [{'sku': 'X', 'qty': 1}, {'sku': 'X', 'qty': 2}]}, kit)
    assert r['plan'] == [{'sku': 'X', 'qty': 3}]

    r = run({'plan': [{'sku': 5, 'qty': 1}, {'sku': 'Y', 'qty': True}, {'sku': 'Z', 'qty': 0}]}, kit)
    assert r['ok'] is True and r['plan'] == [] and len(r['dropped']) == 3
    assert saved[-1] == r['plan']
