def test(run, kit):
    r=run({'mode':'write'},kit)
    assert r['written'] and r['card']['skills'][0]['id']=='inventory_checkout'
    assert run({'mode':'invalid'},kit)['error']=='invalid mode'
