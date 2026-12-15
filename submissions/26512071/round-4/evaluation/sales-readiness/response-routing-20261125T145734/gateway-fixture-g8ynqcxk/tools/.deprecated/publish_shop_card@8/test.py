def test(run, kit):
    r = run({}, kit)
    assert r['ok'] is True
    assert r['products'] == []
    assert '전달 게이트 검증 실패로 판매 일시 중지' in r['description_suffix']
