def test(run, kit):
    r = run({}, kit)
    assert r['ab_gx'] == 3000, r
    assert r['ab_other'] == 4000, r
    assert r['ab_c'] == 4000, r
    assert r['ab_goods'] == 3000, r
    return True