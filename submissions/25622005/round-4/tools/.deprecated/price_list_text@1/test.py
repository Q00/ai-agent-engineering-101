def test(run,kit):
 inv={'units':[{'unit':'u1'},{'unit':'u2'},{'unit':'u3'},{'unit':'u4'},{'unit':'u5'}]}
 prices=[{'unit':'u1','품목':'커피 원두','등급':'A','가격':5000,'할인대상':True},{'unit':'u2','품목':'커피 원두','등급':'A','가격':6000,'할인대상':False},{'unit':'u3','품목':'쌀 5kg','등급':'B','가격':4000},{'unit':'u4','품목':'계란 10구','등급':'A','가격':3000},{'unit':'u5','품목':'과자','등급':'C','가격':1000}]
 r=run({'test_inventory':inv,'test_prices':prices},kit)
 assert r['text'].startswith('[기가커피 soonyshop] 커피·제과 전문점:\n커피 원두 A 6,000원')
 assert '쌀 5kg B 4,000원' in r['text'] and '계란 10구 A 3,000원' in r['text'] and '과자' not in r['text'] and r['lines']
