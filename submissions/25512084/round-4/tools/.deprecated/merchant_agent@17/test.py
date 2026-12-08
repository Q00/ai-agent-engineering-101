def test(run,kit):
 def u(s,name,cat,price=20000,cost=1000):return {'sku':s,'name':name,'category':cat,'list_price':price,'cost':cost,'unit':'u'+s}
 def m(q,us):return run({'_test':True,'text':q,'units':us,'catalog':[]},kit)
 w=u('G00b8acf0','몽베스트 생수 2L','식품>음료>생수',5400,3000);assert m('생수 있어요?',[w])['selected']['sku']==w['sku']
 e=u('G02595b69','Fresh 한끼해줘 1+등급란 40구 특란','식품>계란/유제품>계란');assert m('달걀 있나요?',[e])['selected']['sku']==e['sku']
 s=u('G35745411','국내산 시금치 1kg','식품>야채/과일>신선야채');assert m('잎채소 좀 주세요',[s])['selected']['sku']==s['sku']
 b=u('G78043c87','신라명과 단팥빵 6개입','식품>빵/제과>빵');assert m('빵 있나요?',[b])['selected']['sku']==b['sku']
 g=u('G010b96aa','고구마스틱 500g 대용량과자','식품>기타 가공식품>과자');assert m('고구마 과자 있어요?',[g])['selected']['sku']==g['sku']
 assert m('빵 있어요?',[u('a','식빵','식품>빵'),u('b','단팥빵','식품>빵')])['ambiguous']
 assert m('빵 있어요?',[u('c','단팥빵','식품>빵',3000,4000)])['selected'] is None