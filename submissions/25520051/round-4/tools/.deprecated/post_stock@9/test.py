def test(run, kit):
    r=run({},kit)
    assert '5% 더 할인' not in str(r)
    assert '오늘의 행운 아이템 5% 할인' not in str(r)
