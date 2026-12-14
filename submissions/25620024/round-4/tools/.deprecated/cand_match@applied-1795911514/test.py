def test(run, kit):
    ln = {'name': '두유', 'grade': 'C', 'sku': 's'}; u = {'hours': 26, 'price': 4283}
    p, say = run.__globals__['keep_conditions']('C등급이 아니고 소비기한이 넉넉한 두유 있나요', [(ln, u)])
    assert p == [] and '맞는 재고는' in say and 'C등급으로 주세요' in say
    assert run.__globals__['keep_conditions']('두유 주세요', [(ln, u)]) == ([(ln, u)], '')
    assert run.__globals__['keep_conditions']('C등급으로 주세요', [(ln, u)])[1] == ''
    c = {'hours': 9, 'price': 2707, 'clear': True}
    p, say = run.__globals__['keep_conditions']('계란 있나요', [(ln, c)])
    assert p == [] and '떨이로 주세요' in say and run.__globals__['keep_conditions']('계란 떨이로 주세요', [(ln, c)]) == ([(ln, c)], '')
    g = run.__globals__
    water = [{'id': 'i1', 'sku': 'w', 'name': '몽베스트 생수 2L', 'grade': 'A', 'units': [{'hours': 500, 'price': 3000}]}]
    assert g['match_lines']('취나물 얼마예요?', water) == {} and g['match_lines']('물 있어요?', water)   # 물 in 취나물 is not 생수
    fish = [{'id': 'i1', 'sku': 'f', 'name': '손질 가자미 1팩 (400g 내외)', 'grade': 'B', 'units': [{'hours': 10, 'price': 7000}]}]
    assert g['match_lines']('명란젓 400g 미만 포장', fish) == {} and g['match_lines']('생선 있어요?', fish)   # a size alone is not a product
    egg = [{'id': 'i1', 'sku': 'e', 'name': '한계란 유정란 20구', 'grade': 'B', 'units': [{'hours': 60, 'price': 8000}]},
           {'id': 'i2', 'sku': 'e', 'name': '한계란 유정란 20구', 'grade': 'C', 'units': [{'hours': 20, 'price': 6000}]}]
    assert [ln['grade'] for ln in g['rule_pick']('계란 있어요?', egg, None)] == ['B']      # A/B before C
    assert g['rule_pick']('계란 있어요?', egg, [{'them': '아까'}]) is None and g['rule_pick']('귀리 있나요?', [], None) is None
    assert g['rule_pick']('계란 중 C등급은 제외하고 소량 포장으로 알려주세요', egg, None) is None
    ln_ = {'sku': 'y', 'name': '요거트', 'grade': 'C'}
    p_, s_ = g['keep_conditions']('기한 넉넉한 걸로 주세요', [(ln_, {'hours': 1, 'price': 2160, 'clear': True})])
    assert p_ == [] and s_.startswith('말씀하신 조건(기한 넉넉)') and '대신' not in s_ and '1시간짜리뿐' in s_
    p_, s_ = g['keep_conditions']('기한 넉넉한 걸로 주세요', [(ln_, {'hours': 30, 'price': 2160})])
    assert p_ == [] and '대신' in s_
