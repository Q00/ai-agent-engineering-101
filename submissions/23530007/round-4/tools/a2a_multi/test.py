def test(run, kit):
    r = run({}, kit)
    assert r['bul'] == ['우유', '계란', '사과'], r
    assert r['nl'] == ['계란', '우유', '김치'], r
    assert len(r['parts']) == 3, r
