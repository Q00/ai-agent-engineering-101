def test(run, kit):
    r=run({'name':'쌀 2kg','grade':'B','hours':18,'price':1200}, kit)
    assert r['line']=='시장 인증 B등급 · 상품명 표기: 쌀 2kg'
    r=run({'name':'품절','available':False,'alternatives':[{'name':'총각김치 2kg','grade':'A','hours':20,'price':1500,'available':True}]}, kit)
    assert r['alternative_selected'] is True and r['name']=='총각김치 2kg'
    r=run({'name':'물','requested_volume_ml':500,'unit_volume_ml':2000}, kit)
    assert r['rejected'] is True
