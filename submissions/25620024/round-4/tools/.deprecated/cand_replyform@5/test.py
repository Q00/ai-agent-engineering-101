def test(run, kit):
    r = run({'name':'상등급 쌀 2kg','grade':'B','hours':18,'price':1200}, kit)
    assert r['line'] == '시장 인증 B등급 · 상품명 표기: 상등급 쌀 2kg'
    assert r['name'] == '상등급 쌀 2kg'
    assert r['hours'] == 18
    assert r['price'] == 1200
    r2 = run({'name':'쌀','grade':'C','hours':5,'price':900}, kit)
    assert r2['line'].startswith('시장 인증 C등급 · 상품명 표기:')
