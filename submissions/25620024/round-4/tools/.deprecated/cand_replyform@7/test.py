def test(run, kit):
    r = run({'name':'상등급 쌀 2kg','grade':'B','hours':18,'price':1200}, kit)
    assert r['line'] == '시장 인증 B등급 · 상품명 표기: 상등급 쌀 2kg'
    assert r['name'] == '상등급 쌀 2kg'
    assert r['hours'] == 18 and r['price'] == 1200
    r2 = run({'name':'물 2L 6병','grade':'B','hours':10,'price':900,'requested_volume_ml':500,'unit_volume_ml':2000}, kit)
    assert r2['rejected'] is True
    r3 = run({'name':'계란 20구','grade':'A','hours':24,'price':1500,'requested_count':10,'pack_count':20}, kit)
    assert r3['rejected'] is True
    r4 = run({'name':'나물 낱개','grade':'A','hours':24,'price':800,'requested_unit':'낱개','sale_unit':'낱개'}, kit)
    assert 'rejected' not in r4
