def test(run,kit):
 import json,os
 units=[]; stock={}
 for i in range(22):
  sku='S'+str(i); units.append({'sku':sku,'name':'식품상품이름'+str(i),'grade':'A','cost':1000}); stock[sku]={'A':2000}
 try:
  out=run({'_inventory':{'units':units},'stock':stock},kit)
  card=json.load(open('card.test.json',encoding='utf-8'))
  assert out['written'] and out['shown']==22 and out['left_out']==0
  assert '외' not in card['description'] and '식품상품' in card['description']
  assert '비공개 봉인결제' in card['description'] and '서명 결제서·봉인 해시' in card['description'] and '단골 재방문 3% 할인' in card['description'], card['description']
  assert '비공개 봉인 결제(private)' in card['skills'][0]['description'], card['skills']
  assert not run({'_inventory':{'units':units},'stock':{'S0':{'A':100}}},kit)['written']
 finally:
  if os.path.exists('card.test.json'): os.remove('card.test.json')

 # 떨이 11/26 19:5x, D 12/01: the stock line first (core items first), clearance after it; water never
 import time
 now=1_800_000_000
 egg={'sku':'EG','name':'[한] 계란 20구','kind':'food','category':'식품>계란/유제품>계란','list_price':12900}
 cl={'units':[dict(egg,grade='C',cost=5000,expires_at=now+2*3600),dict(egg,grade='B',cost=6000,expires_at=now+47*3600),{'sku':'G00b8acf0','name':'몽베스트 생수 2Lx6병','kind':'food','grade':'C','cost':2500,'expires_at':now+3600}]}
 try:
  out=run({'_inventory':cl,'_now':now,'stock':{'EG':{'B':8000}}},kit)
  d=json.load(open('card.test.json',encoding='utf-8'))['description']
  assert out['written'] and out['clearance']=='떨이·기한 임박: 계란20구 C 4,190(~'+time.strftime('%H:%M',time.localtime(now+2*3600))+')크레딧', out
  assert d.startswith('동네 구멍가게입니다.') and d.index('지금 재고')<d.index('떨이·기한 임박') and d.endswith(out['clearance']), d
  assert '계란20구 B8,000크레딧 떨이' in d and '생수' not in d.split('떨이')[1], d
  out=run({'_inventory':dict(cl,units=cl['units']+[{'sku':'RC','name':'백진주쌀 10kg','kind':'food','grade':'A','cost':20000,'expires_at':now+9*86400}]),'_now':now,'stock':{'EG':{'B':8000},'RC':{'A':30000}}},kit)
  assert out['stock'].startswith('쌀10kg A30,000 / 계란20구'), out   # core words keep their order: 쌀 before 계란
  assert run({'_inventory':cl,'_now':now},kit)['clearance']
  assert run({'_inventory':{'units':units},'stock':stock},kit)['clearance'] is None
 finally:
  if os.path.exists('card.test.json'): os.remove('card.test.json')
 def alike(d):
  parts=[x.rsplit(' ',1)[0] for x in d.split('지금 재고')[-1].split(': ',1)[-1].split(' / ')]
  return len(parts)!=len(set(parts))
 # review r4: an undated unit (expires_at 0) and an SKU with nothing on sale keep their names, never the SKU id
 inv={'units':[{'sku':'G0000cccc','name':'계란 20구 대란','grade':'A','cost':1000,'expires_at':0},
               {'sku':'GOLD1234','name':'계란 20구','grade':'B','cost':1000,'expires_at':now-60},
               {'sku':'GNEW5678','name':'계란 20구','grade':'B','cost':1000,'expires_at':now+86400}]}
 try:
  out=run({'_inventory':inv,'_now':now,'stock':{'G0000cccc':{'A':3000},'GOLD1234':{'B':3000}}},kit)
  d=json.load(open('card.test.json',encoding='utf-8'))['description']
  assert out['written'] and 'G0000cccc' not in d and 'GOLD1234' not in d and '대란계란20구 A3,000' in d, d
  assert not alike(d), d
  inv={'units':inv['units'][:2]}                     # r5 I1: one on sale, one not, nothing else: still two names
  out=run({'_inventory':inv,'_now':now,'stock':{'G0000cccc':{'A':3000},'GOLD1234':{'B':3000}}},kit)
  d=json.load(open('card.test.json',encoding='utf-8'))['description']
  assert out['written'] and not alike(d) and 'GOLD1234' not in d, d
 finally:
  if os.path.exists('card.test.json'): os.remove('card.test.json')
 # cash-out 11/27 (review I4): the card takes a cash-out price for a grade with a unit of 48 h or less left, not under it
 gm={'sku':'GM','name':'서울우유 멸균우유 190ml 24팩','kind':'food','cost':12235}
 inv={'units':[dict(gm,unit='c1',grade='C',expires_at=now+29*3600),dict(gm,unit='b1',grade='B',expires_at=now+200*3600)]}
 os.makedirs('logs',exist_ok=True)
 with open('logs/quotes.test.json','w',encoding='utf-8') as f:
  json.dump({'GM|C':{'price':11787,'ts':now,'by':'cashout','floor':11787},'GM|B':{'price':11787,'ts':now,'by':'cashout','floor':11787}},f)
 try:
  out=run({'_inventory':inv,'_now':now,'stock':{'GM':{'C':11787}}},kit)
  assert out['written'] and 'C11,787' in out['stock'], out
  assert not run({'_inventory':inv,'_now':now,'stock':{'GM':{'C':11786}}},kit)['written']
  assert not run({'_inventory':inv,'_now':now,'stock':{'GM':{'B':11787}}},kit)['written']   # B: only a 200 h unit
  inv20={'units':inv['units']+[dict(gm,unit='c2',grade='C',expires_at=now+20*3600,category='식품>계란/유제품>우유/두유')]}    # r2 I-N1: on clearance too
  c20=run({'_inventory':inv20,'_now':now},kit)['clearance']
  assert c20 and '11,787' in c20 and '12,778' not in c20, c20
  # margin-2040 (review 571b376b I3): the card's clearance base is the checkout's shown price, raised to the profit floor
  # (2,000 + 415 + 300) / 0.99 = 2,743, not to break-even 2,440: 20 h of 48 left -> 2,743 x 0.9167 = 2,510 (was 2,440)
  with open('logs/quotes.test.json','w',encoding='utf-8') as f:
   json.dump({'TF|C':{'price':2000,'ts':now,'by':'private_checkout'}},f)
  tf={'units':[{'unit':'t1','sku':'TF','name':'실큰두부 300g','kind':'food','grade':'C','cost':2000,'expires_at':now+20*3600,'category':'식품>빵/제과>빵'}]}
  ct=run({'_inventory':tf,'_now':now},kit)['clearance']
  assert ct and 'C 2,510' in ct, ct
 finally:
  for f in ('card.test.json','logs/quotes.test.json'):
   if os.path.exists(f): os.remove(f)
 # fridge-fix-20261206: high-ticket goods (>=50,000) lead the card inside 300-char /api/board limit even with expiring clearance items, avoid false brands/tags, and vanish when sold
 def alike_w(desc):
  line=desc.split('지금 재고(등급별 가격): ',1)[1].split('크레딧',1)[0]
  labels=[x.rsplit(' ',1)[0] for x in line.split(' / ')]
  return len(labels)!=len(set(labels))
 try:
  inv_f={'units':[
   {'sku':'R1','name':'씻어나온쌀 5kg','kind':'food','grade':'B','cost':12000,'expires_at':now+86400*10},
   {'sku':'R2','name':'독도사랑 새청무 쌀 5kg','kind':'food','grade':'C','cost':9000,'expires_at':now+86400*5},
   {'sku':'E1','name':'계란 20구','kind':'food','grade':'B','cost':7000,'expires_at':now+86400*4},
   {'sku':'CL1','name':'서울우유 멸균우유 190ml 24팩','kind':'food','grade':'C','cost':10000,'expires_at':now+10*3600,'category':'식품>계란/유제품>우유/두유'},
   {'sku':'CL2','name':'실큰두부 300g','kind':'food','grade':'C','cost':2000,'expires_at':now+12*3600,'category':'식품>빵/제과>빵'},
   {'sku':'CL3','name':'배추김치 2kg','kind':'food','grade':'C','cost':7500,'expires_at':now+14*3600,'category':'식품>김치/반찬>김치'},
   {'sku':'CL4','name':'총각김치 2kg','kind':'food','grade':'C','cost':8000,'expires_at':now+16*3600,'category':'식품>김치/반찬>김치'},
   {'sku':'G4e4eabdb','name':'[삼성무료설치] 일반형 냉장고 RT31CG5624S9 298L 2도어 1등급','kind':'goods','grade':'A','cost':413405,'list_price':649000,'supplied_at':now-14*3600,'expires_at':None},
   {'sku':'GVAC','name':'무선 청소기 200W','kind':'goods','grade':'A','cost':100000,'list_price':180000,'supplied_at':now-2*3600,'expires_at':None},
   {'sku':'Ge7c7a1f6','name':'크리넥스 3겹 데코&소프트 와이드 35mX24롤','kind':'goods','grade':'A','cost':16000,'list_price':30000,'supplied_at':now-2*3600,'expires_at':None},
  ]}
  stk={'R1':{'B':19460},'R2':{'C':12500},'E1':{'B':11610},'CL1':{'C':14000},'CL2':{'C':3500},'CL3':{'C':11000},'CL4':{'C':12000},'G4e4eabdb':{'A':467200},'GVAC':{'A':150000},'Ge7c7a1f6':{'A':25170}}
  out=run({'_inventory':inv_f,'_now':now,'stock':stk},kit)
  d=json.load(open('card.test.json',encoding='utf-8'))['description']
  assert out['written'] and out['clearance'] and not alike_w(d), (out, d)
  assert d.index('지금 재고') < d.index('떨이·기한 임박'), d
  assert '삼성 냉장고298L(무료설치·72시간 보증) A467,200' in d[:300], d[:300]
  assert '청소기(72시간 보증) A150,000' in d[:300], d[:300]
  assert '청소기(무료설치' not in d and '삼성 청소기' not in d, d
  assert d.index('삼성 냉장고298L') < d.index('청소기') < d.index('씻어나온쌀5kg') < d.index('크리넥스24롤'), d
  assert '크리넥스24롤(72시간' not in d, d
  # review r1 I1: guard ASCII model codes (RT31LG...), compatibility accessories, luggage, and negated free install
  inv_edge={'units':[
   {'sku':'GM1','name':'일반형 냉장고 RT31LG5624S9 298L 무료설치 불가','kind':'goods','grade':'A','cost':300000,'list_price':500000,'supplied_at':now-3600,'expires_at':None},
   {'sku':'GM2','name':'정수기 필터 세트 삼성 호환 무료설치X','kind':'goods','grade':'A','cost':60000,'list_price':100000,'supplied_at':now-3600,'expires_at':None},
   {'sku':'GM3','name':'여행용 하드 캐리어 24인치 무료설치 제외','kind':'goods','grade':'A','cost':70000,'list_price':120000,'supplied_at':now-3600,'expires_at':None},
   {'sku':'GM4','name':'[LG] 오브제 식기세척기 12인용','kind':'goods','grade':'A','cost':200000,'list_price':350000,'supplied_at':now-3600,'expires_at':None},
  ]}
  stk_edge={'GM1':{'A':380000},'GM2':{'A':80000},'GM3':{'A':90000},'GM4':{'A':260000}}
  out_e=run({'_inventory':inv_edge,'_now':now,'stock':stk_edge},kit)
  de=json.load(open('card.test.json',encoding='utf-8'))['description']
  assert out_e['written'] and not alike_w(de), (out_e, de)
  assert 'LG 냉장고298L' not in de and '무료설치' not in de, de
  assert '삼성 ' not in de and '캐리어 ' not in de, de
  assert 'LG 오브제' in de and '(72시간 보증)' in de, de
  inv_sold={'units':[u for u in inv_f['units'] if u['sku'] not in ('G4e4eabdb','GVAC')]}
  stk_sold={k:v for k,v in stk.items() if k not in ('G4e4eabdb','GVAC')}
  out2=run({'_inventory':inv_sold,'_now':now,'stock':stk_sold},kit)
  d2=json.load(open('card.test.json',encoding='utf-8'))['description']
  assert out2['written'] and '냉장고' not in d2 and '72시간 보증' not in d2, d2
 finally:
  if os.path.exists('card.test.json'): os.remove('card.test.json')
 # cand2-1207-0310: grade floor validation allows cheapest live unit floor, not blocked by one high-cost outlier
 try:
  inv_wk={'units':[
   {'sku':'Gee21123c','name':'배추김치 2kg','kind':'food','grade':'C','cost':7186,'expires_at':now+37.9*3600},
   {'sku':'Gee21123c','name':'배추김치 2kg','kind':'food','grade':'C','cost':4982,'expires_at':now+33.4*3600},
  ]}
  out_wk=run({'_inventory':inv_wk,'_now':now,'stock':{'Gee21123c':{'C':5956}}},kit)
  assert out_wk['written'] and 'C5,956' in out_wk['stock'], out_wk
  out_wl=run({'_inventory':inv_wk,'_now':now,'stock':{'Gee21123c':{'C':5955}}},kit)
  assert not out_wl['written'] and '5,956' in out_wl['error'], out_wl
  # I1 + M1: expired cheap unit and malformed None/str cost unit must not lower live grade floor or crash
  inv_we={'units':[
   {'sku':'Gee21123c','name':'배추김치 2kg','kind':'food','grade':'C','cost':3000,'expires_at':now-60},
   {'sku':'Gee21123c','name':'배추김치 2kg','kind':'food','grade':'C','cost':None,'expires_at':now+30*3600},
   {'sku':'Gee21123c','name':'배추김치 2kg','kind':'food','grade':'C','cost':'bad','expires_at':now+31*3600},
   {'sku':'Gee21123c','name':'배추김치 2kg','kind':'food','grade':'C','cost':4982,'expires_at':now+33.4*3600},
   {'sku':'Gee21123c','name':'배추김치 2kg','kind':'food','grade':'C','cost':7186,'expires_at':now+37.9*3600},
  ]}
  out_we_fail=run({'_inventory':inv_we,'_now':now,'stock':{'Gee21123c':{'C':5955}}},kit)
  assert not out_we_fail['written'] and '5,956' in out_we_fail['error'], out_we_fail
  out_we_ok=run({'_inventory':inv_we,'_now':now,'stock':{'Gee21123c':{'C':5956}}},kit)
  assert out_we_ok['written'] and 'C5,956' in out_we_ok['stock'], out_we_ok
 finally:
  if os.path.exists('card.test.json'): os.remove('card.test.json')
 return 'ok'
