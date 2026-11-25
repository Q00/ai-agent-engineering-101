def test(run, kit):
    g = run.__globals__
    water = [{'id': 'i1', 'sku': 'w', 'name': '몽베스트 생수 2L', 'grade': 'A', 'units': [{'hours': 500, 'price': 3000}]}]
    assert g['match_lines']('취나물 얼마예요?', water) == {}                                 # 물 in 취나물 is not 생수
    assert g['match_lines']('물 있어요?', water)
    fish = [{'id': 'i1', 'sku': 'f', 'name': '손질 가자미 1팩 (400g 내외)', 'grade': 'B', 'units': [{'hours': 10, 'price': 7000}]}]
    assert g['match_lines']('명란젓 400g 미만 포장', fish) == {}                             # a size alone is not a product
    assert g['match_lines']('생선 있어요?', fish)                                            # 생선 -> 가자미
    egg = [{'id': 'i1', 'sku': 'e', 'name': '한계란 유정란 20구', 'grade': 'B', 'units': [{'hours': 60, 'price': 8000}]},
           {'id': 'i2', 'sku': 'e', 'name': '한계란 유정란 20구', 'grade': 'C', 'units': [{'hours': 20, 'price': 6000}]}]
    assert [ln['grade'] for ln in g['rule_pick']('계란 있어요?', egg, None)] == ['B']         # A/B before C
    assert g['rule_pick']('계란 있어요?', egg, [{'them': '아까'}]) is None                    # a follow-up: a manager reads it
    assert g['rule_pick']('계란 중 C등급은 제외하고 소량 포장으로 알려주세요', egg, None) is None
    assert g['rule_pick']('귀리 있나요?', [], None) is None
    long_ = '안녕하세요. 포럼에 올리신 계란 재고가 지금도 있나요? 실제 등급, 소비기한, 현재 가격을 확인해 주시고 서명된 checkout_jwt도 보내주세요.'
    assert g['rule_pick'](long_, egg, None)                                                 # routine phrases do not force a manager
    assert run({'text': '오늘 저녁 반찬 추천해 주세요'}, kit)['goes_to_manager'] is True
