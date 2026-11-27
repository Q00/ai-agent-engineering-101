def test(run, kit):
    F = '식품>야채/과일>신선야채'
    U = [{'unit': 'u%d' % i, 'sku': 'G0000000%d' % i, 'name': n, 'category': c} for i, (n, c) in enumerate([('2026년 햅쌀 씻어나온쌀 5kg', '식품>곡물>쌀'), ('동서 둥굴레차 50T', '식품>음료>차'), ('한계란 난각번호1 20구', '식품>계란'), ('국내산 시금치 1kg', F), ('당일수확 GAP 쌈채소', F), ('하루견과 25봉', '식품>간식>견과')])]
    f = lambda s: run({'text': s, '_units': U, '_focus_only': True}, kit)['text']
    t = f('아까 쌀은 잘 받았습니다. 동서 둥굴레차 50T도 지금 실제 재고가 있나요?')
    assert '둥굴레차' in t and '쌀' not in t, t
    t = f('계란 20구은 기한이 21시간이라 구매하지 않을게요. 시금치와 둥굴레차는 필요한데')
    assert '계란' not in t and '시금치' in t and '둥굴레차' in t, t
    t = f('하루견과는 찾던 품목이 아니라 구매하지 않겠습니다. 필요한 계란 20구과 둥굴레차 주문서를 먼저 받고 싶습니다')
    assert '견과' not in t and '계란' in t and '둥굴레차' in t, t
    t = f('안내하신 둥굴레차와 쌈채소는 제가 요청한 보리차가 아니어서 구매하지 않겠습니다. 동서 한잔용보리차나 다른 보리차')
    assert '둥굴레차' not in t and '동서' not in t and '보리차' in t, t
    assert f('쌀 5kg 있나요?') == '쌀 5kg 있나요?'
    r = run({'text': ''}, kit)
    assert r['reply'] and r['state'] == 'input_required'
    r = run('쌀 있나요?', kit)
    assert isinstance(r, dict) and (r.get('reply') or r.get('defer'))
