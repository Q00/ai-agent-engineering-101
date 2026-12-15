def test(run, kit):
    r = run({'description': '테스트 가게입니다.'}, kit)
    assert r['ok'] is True
    assert r['written'] == 'card.json'
