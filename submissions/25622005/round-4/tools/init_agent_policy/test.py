def test(run, kit):
    r = run({'updated': '2026-11-28', 'rules': [{'t': 'a'}], 'buy_targets': [{'sku': 'G1', 'qty': 2, 'mult': 1.3}]}, kit)
    assert r['ok'] and r['length'] <= 1500
    assert r['content']['buy_targets'][0]['sku'] == 'G1'
