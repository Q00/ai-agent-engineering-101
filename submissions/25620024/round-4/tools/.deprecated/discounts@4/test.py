def test(run, kit):
    g = run.__globals__
    c = {'promo': False, 'settled': 3, 'pct': 5, 'rpct': 3, 'epct': 3}
    p, took = g['price_of'](c, 0, {'price': 8000, 'floor': 3000})
    assert p == int(int(int(8000 * .95) * .97) * .97) and took == {'promo': False, 'haggle': True, 'regular': True, 'event': True, 'bundle': False}
    p, took = g['price_of']({**c, 'pct': 0}, 0, {'price': 8000, 'floor': 8000})
    assert p == 8000 and not took['regular'] and not took['event']               # at the floor: no discount, and none is claimed
    p, took = g['price_of']({**c, 'pct': 0}, 0, {'price': 3000, 'floor': 1000, 'clear': True})
    assert p == 3000                                                              # a clearance unit is not discounted again
    p, took = g['price_of']({'promo': True, 'settled': 0, 'pct': 0, 'rpct': 0, 'epct': 0}, 1, {'price': 8000, 'floor': 3000})
    assert p == 8000 and not took['promo']                                        # the promo is for the first pick
    import json, os, time
    now = time.time(); u = {'price': 5000, 'floor': 3500, 'hours': 100}
    z = {'promo': False, 'settled': 3, 'pct': 0, 'rpct': 0, 'epct': 0, 'now': now, 'args': {'claimed_from': '손님-1'}, 'picks': [({'grade': 'C'}, u)]}
    real = g['bundle_ok']
    g['bundle_ok'] = lambda name, now: name == '손님-1'
    p, took = g['price_of'](z, 0, u); assert p == 4250 and took['bundle']                        # 15% off for who just bought A/B
    p, took = g['price_of'](z, 0, {**u, 'floor': 4800}); assert p == 4800                        # never under the floor
    p, took = g['price_of']({**z, 'args': {'claimed_from': '손님-2'}}, 0, u); assert p == 5000 and not took['bundle']
    p, took = g['price_of']({**z, 'picks': [({'grade': 'B'}, u)]}, 0, u); assert p == 5000      # A/B units are not in it
    p, took = g['price_of'](z, 0, {**u, 'hours': 10}); assert p == 5000                          # short-dated C: the clearance rules
    g['bundle_ok'] = real
    old = open('data/settle_state.json', encoding='utf-8').read() if os.path.exists('data/settle_state.json') else None
    if old is None:                                       # only where there is no real ledger state (a staging root)
        os.makedirs('data', exist_ok=True)
        json.dump({'sales': [{'ts': now - 60, 'buyer': 'a', 'grade': 'B'}, {'ts': now - 60, 'buyer': 'b', 'grade': 'B'}, {'ts': now - 30, 'buyer': 'b', 'grade': 'C'},
                             {'ts': now - 4000, 'buyer': 'c', 'grade': 'A'}]}, open('data/settle_state.json', 'w', encoding='utf-8'))
        assert real('a', now) and not real('b', now) and not real('c', now) and not real(None, now)
        os.remove('data/settle_state.json')
