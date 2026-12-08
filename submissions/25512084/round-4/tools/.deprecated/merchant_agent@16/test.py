def test(run,kit):
 def u(s,name,cat,price=20000,cost=1000):return {'sku':s,'name':name,'category':cat,'list_price':price,'cost':cost,'unit':'u'+s}
 def m(q,us):return run({'_test':True,'text':q,'units':us,'catalog':[]},kit)
 w=u('G00b8acf0','몽베스트 생수 2L','식품>음료>주스/코코아/생수',5400,3000);assert m('생수 있어요?',[w])['selected']['sku']==w['sku']
 e=u('G02595b69','한끼 특란 40구','식품>계란/유제품>계란');assert m('달걀 있나요?',[e])['selected']['sku']==e['sku']
 s=u('G010b96aa','고구마스틱 대용량과자','식품>기타 가공식품>과자');assert m('간식 있어요?',[s])['selected']['sku']==s['sku']
 c=u('G000f6cda','이중암막커튼','가구/침구>침구/홈데코>커튼');assert m('커텐 있나요?',[c])['selected']['sku']==c['sku']
 assert m('생수 있어요?',[u('x','생수','음료',5400,6000)])['selected'] is None
 a=u('a','소화 우유 24팩','식품>계란/유제품>우유/두유');b=u('b','바나나맛 우유','식품>계란/유제품>우유/두유');assert m('우유 있어요?',[a,b])['ambiguous']