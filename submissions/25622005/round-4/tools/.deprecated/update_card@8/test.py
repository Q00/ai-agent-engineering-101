def test(run,kit):
 r=run({'test_prices':[{'sku':'Gtest','품목':'요거트','등급':'C','가격':425}]},kit)
 assert r.get('ok') and r['products'][0]['price']==425 and r['description'].startswith('soonyshop은 아침 식탁·카페 전문점입니다.')
