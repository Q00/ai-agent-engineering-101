def test(run, kit):
    ln = {'sku': 'egg', 'grade': 'B', 'name': '계란', 'units': [1, 2]}
    f = run.__globals__['care_lines']
    assert '자주 찾으시는 계란' in f('김-1', [{'kind': 'staple', 'sku': 'egg', 'item': '계란'}], [ln], None)[0]
    assert f('김-1', [{'kind': 'staple', 'sku': 'egg', 'item': '계란'}], [dict(ln, grade='C')], None) == []
    g = run.__globals__
    L = [{'id': 'i1', 'sku': 'egg', 'name': '한계란 유정란 20구', 'grade': 'B', 'units': [{'hours': 50, 'price': 8000}]}]
    c = g['care_lines']('이태식-c58c', [{'kind': 'lead', 'wanted': '계란', 'item': '한계란 유정란 20구', 'sku': 'egg', 'spec_gap': '60구 / 20구'}], L, None)
    assert '이태식님' in c[0] and '규격과 다릅니다' in c[0]
    c = g['care_lines']('이태식-c58c', [{'kind': 'lead', 'wanted': '계란', 'item': '한계란 유정란 20구', 'sku': 'egg'}], [], None)
    assert '다른 분께 팔렸습니다' in c[0] and '죄송' in c[0]                         # it sold out since
    assert '고쳤습니다' in g['care_lines']('김은선-6a20', [{'kind': 'payment_failed'}], [], None)[0]
    assert '7,895크레딧은 환불' in g['care_lines']('최규환-d79a', [{'kind': 'refunded', 'amount': 7895, 'tx_hash': '0xbb46edddd4'}], [], None)[0]
    assert '지금은 있습니다' in g['care_lines']('경병권-eb34', [{'kind': 'missing', 'wanted': ['계란']}], L, None)[0]
