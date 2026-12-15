import time

def test(run, kit):
    now = time.time()
    units = [
        {'unit': 'U1', 'sku': 'Ge7c7a1f6', 'name': '크리넥스 3겹 24롤', 'grade': 'A', 'cost': 3000, 'list_price': 6000, 'expires_at': 0},
        {'unit': 'U2', 'sku': 'G00b8acf0', 'name': '생수 2L 6개입', 'grade': 'A', 'cost': 1500, 'list_price': 3000, 'expires_at': now + 3600 * 2000},
    ]
    pr = {'override': {'Ge7c7a1f6': 2000}, 'A': 1.0, 'B': 0.8, 'C': 0.6}
    r = run({'text': '휴지 있어요?', '_units': units, '_buyers': {}, '_prices': pr, 'context_id': 'tctx1'}, kit)
    cks = r['data']['checkouts']
    assert len(cks) == 1 and cks[0]['item'] == 'Ge7c7a1f6', r
    assert cks[0]['price'] >= 3334, cks[0]
    r2 = run({'text': '세탁세제 있나요?', '_units': units, '_buyers': {}, '_prices': pr, 'context_id': 'tctx2'}, kit)
    assert 'checkouts' not in (r2.get('data') or {}), r2
