def test(run,kit):
    assert run({'name':'쌀 2kg','grade':'B','hours':18,'price':1200},kit)['line']=='시장 인증 B등급 · 상품명 표기: 쌀 2kg'
    r=run({'requested_name':'총각김치','requested_package':'2kg','name':'품절','available':False,'alternatives':[{'name':'총각김치','package':'2kg','grade':'A','available':True}]},kit);assert r['alternative_selected']
    assert run({'name':'품절','available':False,'requested_name':'총각김치','requested_package':'2kg','alternatives':[{'name':'총각김치','package':'1kg','available':True}]},kit)['rejected']
    assert run({'name':'물','requested_volume_ml':500,'unit_volume_ml':2000},kit)['rejected']
    r=run({'name':'쌀','payment':True,'reserved_sku':'R1','rows':[{'sku':'R1'},{'sku':'X'},{'sku':'R1'}]},kit);assert [x['sku'] for x in r['rows']]==['R1','X']
    assert run({'name':'쌀','requested_min_hours':24,'hours':18},kit)['rejected']
    assert not run({'name':'쌀','requested_min_hours':24,'hours':30},kit).get('rejected',False)
