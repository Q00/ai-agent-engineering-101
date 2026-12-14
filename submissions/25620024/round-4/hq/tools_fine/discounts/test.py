def test(run, kit):
    g = run.__globals__
    c = {'promo': False, 'settled': 3, 'pct': 5, 'rpct': 3, 'epct': 3}
    p, took = g['price_of'](c, 0, {'price': 8000, 'floor': 3000})
    assert p == int(int(int(8000 * .95) * .97) * .97) and took == {'promo': False, 'haggle': True, 'regular': True, 'event': True}
    p, took = g['price_of']({**c, 'pct': 0}, 0, {'price': 8000, 'floor': 8000})
    assert p == 8000 and not took['regular'] and not took['event']               # at the floor: no discount, and none is claimed
    p, took = g['price_of']({**c, 'pct': 0}, 0, {'price': 3000, 'floor': 1000, 'clear': True})
    assert p == 3000                                                              # a clearance unit is not discounted again
    p, took = g['price_of']({'promo': True, 'settled': 0, 'pct': 0, 'rpct': 0, 'epct': 0}, 1, {'price': 8000, 'floor': 3000})
    assert p == 8000 and not took['promo']                                        # the promo is for the first pick
