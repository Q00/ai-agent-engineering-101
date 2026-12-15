def test(run, kit):
    C = {'checkouts': [{'sku': 'Gae4ac358', 'checkout_jwt': 'x'}]}
    a = '주문서 1개입니다.\n1번 [동아식품]감자 전분 1kg (국산) (SKU Gae4ac358) B등급, 기한 22일 남음, 3,830원(정가 5,800원)\n양파: 지금 없음, 다음 입고(약 20분 뒤) buy에 가게 이름 yms979만 넣으세요.'
    t = run({'_compact_test': {'reply': a, 'data': C}}, kit)['reply']
    assert '양파는 지금 없습니다' in t and '1) 감자 전분 1kg' in t and '3,830원' in t and len(t) <= 200, t
    b = '사과는 지금 없습니다(다음 입고 약 20분 뒤).\n주문서 2개입니다.\n1번 [본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩) (SKU G00b8acf0) A등급, 기한 25일 남음, 3,930원(정가 5,400원)\n2번 (비슷한 것) [오뚜기/농심/삼양/팔도] 봉지라면 50종 골라담기 (SKU Ge30dbaab) B등급, 기한 21일 남음, 6,060원(정가 8,000원)\n나머지 1개 주문서는 "다음"이라고 하시면 하나씩 드립니다.'
    t = run({'_compact_test': {'reply': b, 'data': C}}, kit)['reply']
    assert t.startswith('사과는 지금 없습니다') and '3,930원' in t and '6,060원' in t and '"다음"' in t and len(t) <= 200, t
    c = '우유는 지금 없습니다. 찾으시는 건 지금 없지만 나머지는 아래에 있습니다. 사과는 지금 없습니다(다음 입고 약 20분 뒤).\n주문서 2개입니다.\n1번 1.맛있는 두유 GT 검은콩 190ml x 24개 (SKU G7e3bf262) B등급, 기한 45시간 남음, 7,630원(정가 10,900원)\n2번 한계란 난각번호 1번 계란 무항생제 유정란 20구 (SKU Gab7c8b3d) B등급, 기한 2일 남음, 7,250원(정가 9,000원)\n나머지 1개 주문서는 "다음"이라고 하시면 하나씩 드립니다.'
    t = run({'_compact_test': {'reply': c, 'data': C}}, kit)['reply']
    assert '사과는 지금 없습니다' in t and '7,630원' in t and '7,250원' in t and len(t) <= 200, t
    t = run({'_compact_test': {'reply': '쌀은 지금 없습니다.', 'data': {}}}, kit)['reply']
    assert t == '쌀은 지금 없습니다.', t
