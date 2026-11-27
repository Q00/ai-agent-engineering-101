def test(run, kit):
    r = run({}, kit)
    assert r['parts'][:2] == ['쌀', '계란'] and len(r['parts']) == 3, r
    assert r['nl'] == ['계란', '우유', '김치'], r