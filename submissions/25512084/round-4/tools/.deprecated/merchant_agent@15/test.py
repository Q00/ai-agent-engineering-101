def test(run,kit):
 def m(q,us):return run({'_test':True,'text':q,'units':us,'catalog':[]},kit)
 def u(s,name,category,price=20000,cost=1000):return {'sku':s,'name':name,'category':category,'list_price':price,'cost':cost,'unit':'unit-'+s}
 w=u('G00b8acf0','몽베스트 생수 2L','식품>음료>생수',5400,3569); assert m('생수 있어요?',[w])['selected']['sku']==w['sku']
 s=u('G35745411','국내산 시금치 1kg','식품>야채/과일>신선야채'); assert m('시금치 있나요?',[s])['selected']['sku']==s['sku']
 a=u('G36ca7485','제철과일 사과 2kg','식품>야채/과일>신선과일'); assert m('사과 좀 주세요',[a])['selected']['sku']==a['sku']
 k=u('K1','총각김치 2kg','식품>김치'); assert m('알타리김치 있어요?',[k])['selected']['sku']==k['sku']
 b=u('B1','두툼한 침대 매트 패드','가구/침구>침구'); assert m('침대패드 있나요?',[b])['selected']['sku']==b['sku']
 c=u('C1','원두 커피 12개','식품>음료>커피'); t=u('T1','녹차 티백','식품>음료>차'); assert m('커피 있어요?',[c,t])['selected']['sku']=='C1'
 assert m('아무거나 추천해 주세요',[w,s])['selected'] is None
 low=u('L1','생수 500ml','식품>음료>생수',1000,800); assert m('생수 있어요?',[low])['selected'] is None
