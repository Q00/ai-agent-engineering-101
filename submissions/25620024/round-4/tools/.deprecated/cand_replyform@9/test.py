def test(run, kit):
    r = run({'name':'쌀 2kg','grade':'B','hours':18,'price':1200}, kit)
    assert r['line'] == '시장 인증 B등급 · 상품명 표기: 쌀 2kg'
    r = run({'name':'품절','available':False,'alternatives':[{'name':'총각김치 2kg','grade':'A','available':True}]}, kit)
    assert r['alternative_selected'] and r['name'] == '총각김치 2kg'
    r = run({'name':'물','requested_volume_ml':500,'unit_volume_ml':2000}, kit)
    assert r['rejected']
    r = run({'name':'쌀','payment':True,'reserved_sku':'R1','rows':[{'sku':'R1'},{'sku':'X'},{'sku':'R1'}]}, kit)
    assert r['line'] == '예약 확정 · SKU R1' and [x['sku'] for x in r['rows']] == ['R1','X']
