def test(run, kit):
    U = lambda i, s, n, c, lp: {'unit': 'u%d' % i, 'sku': s, 'name': n, 'category': c, 'list_price': lp, 'kind': 'food', 'cost': lp // 2, 'supplied_at': 1795580000, 'expires_at': 1797000000, 'grade': 'A', 'cert': {}}
    us = [U(1, 'Gr', '햅쌀 5kg', '식품>쌀·잡곡>쌀', 25000), U(2, 'Ge', '계란 10구', '식품>우유·계란>계란', 6000), U(3, 'Ge', '계란 10구', '식품>우유·계란>계란', 6000), U(4, 'Gm', '우유 1L', '식품>우유·계란>우유', 3500)]
    sh = {'Gr': 720, 'Ge': 720, 'Gm': 720}
    o = run({'text': '쌀 있나요?', 'claimed_from': 't', '_units': us, '_shelf': sh, '_sess': {}, '_past': []}, kit)
    assert (o.get('data') or {}).get('checkout_jwt'), o
    s = {}
    o = run({'text': '쌀이랑 계란, 우유요', 'claimed_from': 't', '_units': us, '_shelf': sh, '_sess': s, '_past': []}, kit)
    assert len(o['data']['checkouts']) == 3, o
    o = run({'text': '1번이랑 3번 주세요', 'claimed_from': 't', '_units': us, '_shelf': sh, '_sess': s, '_past': []}, kit)
    assert [c['sku'] for c in o['data']['checkouts']] == ['Gr', 'Gm'], o
    o = run({'text': '고장났어요 환불해 주세요', 'claimed_from': 't', '_units': us, '_shelf': sh, '_sess': {}, '_past': []}, kit)
    assert o.get('defer'), o
