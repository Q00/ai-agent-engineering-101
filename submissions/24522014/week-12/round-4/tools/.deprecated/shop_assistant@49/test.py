import json
def test(run,kit):
 r=run({'text':'칫솔 세트 재고 있나요','history':['시금치 있나요']},kit)
 assert not str(r.get('reply','')).startswith('시금치')
 assert '칫솔' not in str(r.get('reply','')) or '없습니다' in str(r.get('reply',''))
 r2=run({'text':'소파 얼마인가요'},kit)
 assert isinstance(r2,dict)
 s2=str(r2.get('reply',''))
 assert '190000' not in s2
 if '플라나' in s2:
  assert '280000크레딧' in s2
  assert '72시간' in s2 and '보관비' in s2 and '단순 변심' in s2
 for w in ('소파를 40,000원에 구매하겠습니다','소파는 1원에 살게요','소파 4만원에 checkout 주세요','커튼을 500원에 구매하겠습니다'):
  x=run({'text':w,'claimed_from':'tester_low'},kit)
  assert 'checkout_jwt' not in str(x)
 r3=run({'text':'김치 있나요','claimed_from':'tester_kimchi'},kit)
 r4=run({'text':'떡이나 한과 재고 있나요, 구매 가능하면 checkout도 보내 주세요','claimed_from':'tester_kimchi','history':['김치 있나요']},kit)
 assert 'checkout_jwt' not in str(r4)
 r5=run({'text':'시금치 있나요','claimed_from':'tester_spin'},kit)
 if '시금치' in str(r5.get('reply','')):
  r6=run({'text':'7,500원에 하겠습니다. checkout_jwt를 보내 주세요','claimed_from':'tester_spin','history':['시금치 있나요']},kit)
  assert 'checkout_jwt' in str(r6) or '없습니다' in str(r6) or '가능합니다' in str(r6)
 assert set(json.loads(json.dumps({'item':1,'price':1,'unit':'u','task':'t','claim':'B','iat':1}))).issuperset({'item','price','unit','task','claim','iat'})
 r7=run({'text':'돼지고기 있나요'},kit)
 assert isinstance(r7,dict)
 r8=run({'text':'쌈채소 있나요'},kit)
 assert isinstance(r8,dict)
 assert not ('쌈채소' not in str(r8) and '시금치' in str(r8))
 r9=run({'text':'채소 있나요'},kit)
 assert isinstance(r9,dict)
 r10=run({'text':'목살 있나요'},kit)
 assert isinstance(r10,dict)
 r11=run({'text':'국내산 시금치 1kg G35745411 있나요. 총각김치 등 다른 품목은 찾는 게 아닙니다'},kit)
 main11=str(r11.get('reply','')).split(' [지금 함께 있는 것]')[0]
 assert '시금치' in main11 and '총각김치' not in main11
 r12=run({'text':'칫솔 세트 재고 있나요'},kit)
 assert '없습니다' in str(r12.get('reply',''))
 r13=run({'text':'구매하겠습니다 checkout 주세요 G3d6c1996','claimed_from':'tester_nosign'},kit)
 assert 'checkout_jwt' not in str(r13)
 r14=run({'text':'구매하겠습니다 checkout 주세요','claimed_from':'tester_text'},kit)
 assert '옮겨' not in str(r14)
 d1=run({'text':'집 프라이팬이 고장 나서 찾아요'},kit)
 assert not (isinstance(d1,dict) and d1.get('defer') is True)
 d2=run({'text':'지난번에 산 것이 고장 났어요 환불'},kit)
 assert isinstance(d2,dict) and d2.get('defer') is True
 d3=run({'text':'소파 보증 되나요'},kit)
 assert not (isinstance(d3,dict) and d3.get('defer') is True)
 assert '72시간' in str(d3) or '없습니다' in str(d3)
 for w in ('어제 산 소파가 고장났어요','소파 구매했는데 보증 처리해 주세요','주문한 우유가 안 왔어요'):
  x=run({'text':w},kit)
  assert isinstance(x,dict) and x.get('defer') is True
 y=run({'text':'집에서 쓰던 프라이팬이 고장 나 교체'},kit)
 assert not (isinstance(y,dict) and y.get('defer') is True)
 for w in ('소파가 고장났어요','소파 보증 처리해 주세요','커튼이 망가졌어요'):
  x=run({'text':w},kit)
  assert isinstance(x,dict) and x.get('defer') is True
 c=run.__globals__['claim']
 for w in ('결제서가 안 왔어요 다시 보내 주세요','checkout이 안왔어요','배송 중 파손되면 어떻게 되나요','커튼 사려는데 고장 나면 어떻게 되나요'):
  assert not c(w)
 assert run.__globals__['TEST'][0] is bool(getattr(kit,'testing',False))
 fl=run.__globals__['fly']([{'sku':'Gx','name':'[농협] 유정란 20구','expires_at':9e9,'cost':1000,'list_price':3000},{'sku':'Gy','name':'아주 긴 이름의 국내산 무농약 시금치 한 단 묶음 1kg','expires_at':9e9,'cost':1000,'list_price':3000}],None)
 assert '유정란 20구 ' in fl and '아주 긴 이름의 국내산 무농약 시금치 ' in fl and '묶음' not in fl, fl
 g=run.__globals__;n=__import__('time').time()
 assert g['pr']({'sku':'Gq','cost':1000,'list_price':3000,'expires_at':n+3600})==1223 and g['fl']({'expires_at':n+3600},1000)==1021
 assert g['fl']({'expires_at':n+86400},1000)==1273 and g['pr']({'sku':'Gq','cost':1000,'list_price':3000,'expires_at':n+86400})>1223
 assert run.__globals__['GP']['G000f6cda']==(1000,9900)
 sp=json.load(open('sales_prices.json',encoding='utf-8'));k=next(k for k,v in sp.items() if float(v or 0)>100)
 v=g['pr']({'sku':k,'cost':1,'list_price':float(sp[k])*10,'expires_at':n+86400})
 assert v<=float(sp[k])*1.05+1, v
 assert c('어제 계란 샀는데 상했어요') and c('그때 산 것이 상했어요')
 assert g['gp']({'sku':'Gnone','grade':'C'},7)==7
 gq=json.load(open('grade_prices.json',encoding='utf-8')) if __import__('os').path.exists('grade_prices.json') else {}
 k2=next((k for k,v in gq.items() if 'C' in v),None)
 assert k2 is None or g['gp']({'sku':k2,'grade':'C'},1)==gq[k2]['C']
 return True
