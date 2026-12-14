def test(run,kit):
 r=run({'test_prices':[{'sku':'G1','품목':'수입 치즈','등급':'B','가격':900},{'sku':'G2','품목':'아메리카노 원두커피','등급':'A','가격':1200}]},kit)
 assert r.get('ok') and r.get('name')=='기가커피 soonyshop'
 assert r['products'][0]['sku']=='G2'
 assert '수입 치즈' in r['description']