def test(run, kit):
    r = run({}, kit)
    assert r['ok'] and r['small'] == 20 and r['large'] == 40
