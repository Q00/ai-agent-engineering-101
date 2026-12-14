def test(run,kit):
 inv={'units':[{'unit':'a'},{'unit':'b'},{'unit':'c'}]}
 ps=[{'unit':'a','품목':'커피 원두','등급':'A','가격':6000},{'unit':'b','품목':'커피 원두','등급':'C','가격':2000},{'unit':'c','품목':'과자','등급':'B','가격':1000}]
 r=run({'test_inventory':inv,'test_prices':ps},kit)
 assert '커피 원두 A 6,000원' in r['text']
 assert '커피 원두 C 2,000원 C등급 특가' in r['text']
 assert '과자 B 1,000원' in r['text']
 assert '재방문 단골 고객 3% 추가 할인(정상가 기준)' in r['text']
