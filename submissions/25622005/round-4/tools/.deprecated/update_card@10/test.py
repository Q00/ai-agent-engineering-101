def test(run,kit):
 p=[{'sku':'secretA','품목':'아주 긴 이름의 커피믹스 상품','등급':'A','가격':1000}]+[{'sku':str(i),'품목':'품목'+str(i),'등급':'B','가격':900} for i in range(11)]+[{'sku':'secretC','품목':'초특가 긴 상품명','등급':'C','가격':300} for _ in range(9)]
 r=run({'test_prices':p},kit)
 assert r['ok'] and r['ab']==10 and r['c']==8 and r['count']==18
 assert all(len(x['item'])<=12 and 'sku' not in x for x in r['products'])
 assert 'secret' not in str(r['products'])
