def test(run,kit):
    r=run({'_selftest':'multi','phrases':['계란 20구 등급별로 각각 가격과 기한 알려주세요','등급마다 재고 있나요','계란 B등급 얼마','김치 C등급 재고?']},kit)
    d=r['detected']
    assert '계란 20구 등급별로 각각 가격과 기한 알려주세요' in d, d
    assert '등급마다 재고 있나요' in d, d
    assert '계란 B등급 얼마' not in d, d
    assert '김치 C등급 재고?' not in d, d
    assert len(d)==2, d
