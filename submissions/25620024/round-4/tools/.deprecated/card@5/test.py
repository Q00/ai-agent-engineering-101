def test(run, kit):
    d = run({}, kit)['card_text']
    assert '집밥 재료 전문' in d and '② 다른 가게의 최근 거래가' in d and '⑥ 오픈 기념 특가 찬스' in d
