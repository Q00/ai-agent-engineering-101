def test(run, kit):
    r = run({'name': 'a2a_price', 'dest': 'a2a_price_base.py'}, kit)
    assert r['ok'] and r['len'] > 1000, r