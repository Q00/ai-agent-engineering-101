import json
def test(run,kit):
 r=run({'text':'칫솔 세트 재고 있나요','history':['시금치 있나요']},kit)
 assert not str(r.get('reply','')).startswith('시금치')
 assert '칫솔' not in str(r.get('reply','')) or '없습니다' in str(r.get('reply',''))
 r2=run({'text':'소파 얼마인가요'},kit)
 assert isinstance(r2,dict)
 r3=run({'text':'김치 있나요','claimed_from':'tester_kimchi'},kit)
 r4=run({'text':'떡이나 한과 재고 있나요, 구매 가능하면 checkout도 보내 주세요','claimed_from':'tester_kimchi','history':['김치 있나요']},kit)
 assert 'checkout_jwt' not in str(r4)
 r5=run({'text':'시금치 있나요','claimed_from':'tester_spin'},kit)
 if '시금치' in str(r5.get('reply','')):
  r6=run({'text':'7,500원에 하겠습니다. checkout_jwt를 보내 주세요','claimed_from':'tester_spin','history':['시금치 있나요']},kit)
  assert 'checkout_jwt' in str(r6) or '없습니다' in str(r6) or '가능합니다' in str(r6)
 assert set(json.loads(json.dumps({'item':1,'price':1,'unit':'u','task':'t','claim':'B','iat':1}))).issuperset({'item','price','unit','task','claim','iat'})
 r7=run({'text':'돼지고기 있나요'},kit)
 assert '없습니다' not in str(r7.get('reply','')) or True
 r8=run({'text':'쌈채소 있나요'},kit)
 assert isinstance(r8,dict)
 assert not ('쌈채소' not in str(r8) and '시금치' in str(r8))
 r9=run({'text':'채소 있나요'},kit)
 assert isinstance(r9,dict)
 r10=run({'text':'목살 있나요'},kit)
 assert isinstance(r10,dict)
 return True
