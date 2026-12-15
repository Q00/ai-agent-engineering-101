def test(run,kit):
 import json,os
 inv={'units':[{'sku':'A1','name':'우유 24팩','grade':'B','cost':1000},{'sku':'A1','name':'우유 24팩','grade':'B','cost':1100},{'sku':'B2','name':'쌀 5kg','grade':'C','cost':2000}]}
 try:
  out=run({'_inventory':inv},kit)
  card=json.load(open('card.test.json',encoding='utf-8'))
  assert out['written'] and out['shown']==2 and out['left_out']==0
  assert '우유24팩 B' in card['description'] and '쌀5kg C' in card['description']
  assert card['name']=='노차네 구멍가게'
  assert card['description'].startswith('동네 구멍가게입니다. 생수·우유·쌀·계란·면·과일과 단골 안부를 챙깁니다. 비공개 봉인결제로 공개 장부 내역은 숨기고, 서명 결제서·봉인 해시·정직한 등급/기한·보증 환불로 확실하게 거래합니다.')
  assert '단골 재방문 3% 할인' in card['description'], card['description']
  assert '비공개 봉인 결제(private)' in card['skills'][0]['description'], card['skills']
 finally:
  if os.path.exists('card.test.json'): os.remove('card.test.json')

 # 떨이 11/26 19:5x, D 12/01: stock prices (core items first) right after the fixed description, clearance after them
 import time
 now=1_800_000_000
 egg={'sku':'EG','name':'[한] 계란 20구','kind':'food','category':'식품>계란/유제품>계란','list_price':12900}
 cl={'units':[dict(egg,grade='C',cost=5000,expires_at=now+2*3600),dict(egg,grade='C',cost=5000,expires_at=now+6*3600),dict(egg,grade='A',cost=7000,expires_at=now+47*3600),{'sku':'G00b8acf0','name':'몽베스트 생수 2Lx6병','kind':'food','grade':'C','cost':2500,'expires_at':now+3600}]}
 try:
  out=run({'_inventory':cl,'_now':now},kit)
  card=json.load(open('card.test.json',encoding='utf-8'))
  assert out['clearance']=='떨이·기한 임박: 계란20구 C 4,190(~'+time.strftime('%H:%M',time.localtime(now+2*3600))+')크레딧', out
  d=card['description']
  assert d.index('지금 재고')<d.index('떨이·기한 임박') and '생수' not in d.split('지금 재고')[1].split('떨이')[1], d
  assert d.index('계란20구 C')<d.index('생수2L'), d                    # core item before the rest
  assert '계란20구 C5,975' in d[:160+len('계란20구 C5,975')], d          # its price within the first 160 chars
  out=run({'_inventory':inv},kit)
  assert out['clearance'] is None and '떨이' not in json.load(open('card.test.json',encoding='utf-8'))['description']
 finally:
  if os.path.exists('card.test.json'): os.remove('card.test.json')
 # markdown (11/30 18:5x review I1): Gf94dc1cb on the card at 11,500, not at its cost floor 31,533
 md={'units':[{'sku':'Gf94dc1cb','name':'안동제비원 전통된장 3kg','grade':'B','cost':30802,'expires_at':now+22*86400},{'sku':'B2','name':'쌀 5kg','grade':'C','cost':2000}]}
 try:
  out=run({'_inventory':md,'_now':now},kit)
  assert 'B11,500' in out['stock'] and '31,533' not in out['stock'] and 'C2,743' in out['stock'], out   # 2,000 + 415 + 300 profit (11/30 #14522)
 finally:
  if os.path.exists('card.test.json'): os.remove('card.test.json')
 def alike(d):
  parts=[x.rsplit(' ',1)[0] for x in d.split('지금 재고')[-1].split(': ',1)[-1].split(' / ')]
  return len(parts)!=len(set(parts))
 # review r4: an undated unit (expires_at 0) and an SKU with nothing on sale keep their names, never the SKU id
 inv={'units':[{'sku':'G0000cccc','name':'계란 20구 대란','grade':'A','cost':1000,'expires_at':0},
               {'sku':'GOLD1234','name':'계란 20구','grade':'B','cost':1000,'expires_at':now-60}]}
 try:
  out=run({'_inventory':inv,'_now':now},kit)
  d=json.load(open('card.test.json',encoding='utf-8'))['description']
  assert out['written'] and 'G0000cccc' not in d and 'GOLD1234' not in d, d
  assert not alike(d), d                         # r5 I1: never two alike
 finally:
  if os.path.exists('card.test.json'): os.remove('card.test.json')
 # owner-1202 nonfood3: a goods unit (Kleenex B, 24 h held) on the card at the goal (3) floor (16,020 x 1.12 + 210) / 0.87
 gd={'units':[{'sku':'Ge7c7a1f6','name':'크리넥스 3겹 데코&소프트 와이드 35mX24롤','kind':'goods','grade':'B','cost':16020,'supplied_at':now-24*3600,'expires_at':None}]}
 try:
  out=run({'_inventory':gd,'_now':now},kit)
  assert 'B20,865' in out['stock'], out
 finally:
  if os.path.exists('card.test.json'): os.remove('card.test.json')
 # auditfix-1205: card uses live quotes.json, keeps C<=B<=A order, omits expired, and clearance never exceeds regular
 qmix={
  'RICE|B':{'price':17760,'ts':now-60,'by':'forum_menu'},
  'SOY|C':{'price':8200,'ts':now-60,'by':'forum_menu'},
 }
 inv2={'units':[
  {'sku':'RICE','name':'독도사랑 새청무 쌀 5kg','kind':'food','grade':'B','cost':11000,'expires_at':now+10*86400},
  {'sku':'KIM','name':'배추김치 2kg','kind':'food','grade':'C','cost':7600,'expires_at':now+5*86400},
  {'sku':'KIM','name':'배추김치 2kg','kind':'food','grade':'B','cost':7200,'expires_at':now+5*86400},
  {'sku':'SOY','name':'완전두유 190ml 20입','kind':'food','category':'식품>계란/유제품>우유/두유','grade':'C','cost':4000,'list_price':12000,'expires_at':now+15*3600},
  {'sku':'EXP1','name':'상한우유 1L','kind':'food','grade':'C','cost':1000,'expires_at':now-10},
 ]}
 try:
  out=run({'_inventory':inv2,'_now':now,'_quotes':qmix},kit)
  assert 'B17,760' in out['stock'], out
  assert '배추김치2kg C8,864·B8,864' in out['stock'], out
  assert '두유190ml×20입 C8,200' in out['stock'], out
  assert out['clearance'] and '두유190ml×20입 C 6,660' in out['clearance'], out
  assert '상한우유' not in out['stock'], out
 finally:
  if os.path.exists('card.test.json'): os.remove('card.test.json')
 # fridge-fix-20261206: high-ticket goods (>=50,000) lead the card inside 300-char /api/board limit even with expiring clearance items, avoid false brands/tags, and vanish when sold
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
 q_f={'G4e4eabdb|A':{'price':467200,'ts':now-60,'by':'forum_menu'},'GVAC|A':{'price':150000,'ts':now-60,'by':'forum_menu'}}
 try:
  out=run({'_inventory':inv_f,'_now':now,'_quotes':q_f},kit)
  d=json.load(open('card.test.json',encoding='utf-8'))['description']
  assert out['written'] and out['clearance'] and not alike(d), (out, d)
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
  q_edge={'GM1|A':{'price':380000,'ts':now-60,'by':'forum_menu'},'GM2|A':{'price':80000,'ts':now-60,'by':'forum_menu'},'GM3|A':{'price':90000,'ts':now-60,'by':'forum_menu'},'GM4|A':{'price':260000,'ts':now-60,'by':'forum_menu'}}
  out_e=run({'_inventory':inv_edge,'_now':now,'_quotes':q_edge},kit)
  de=json.load(open('card.test.json',encoding='utf-8'))['description']
  assert out_e['written'] and not alike(de), (out_e, de)
  assert 'LG 냉장고298L' not in de and '무료설치' not in de, de
  assert '삼성 ' not in de and '캐리어 ' not in de, de
  assert 'LG 오브제' in de and '(72시간 보증)' in de, de
  inv_sold={'units':[u for u in inv_f['units'] if u['sku'] not in ('G4e4eabdb','GVAC')]}
  out2=run({'_inventory':inv_sold,'_now':now,'_quotes':q_f},kit)
  d2=json.load(open('card.test.json',encoding='utf-8'))['description']
  assert out2['written'] and '냉장고' not in d2 and '72시간 보증' not in d2, d2
 finally:
  if os.path.exists('card.test.json'): os.remove('card.test.json')
 # cand2-1207-0310: card grade price must not be skewed by one high-cost outlier unit
 try:
  q_kim={'Gee21123c|C':{'price':5567,'ts':now-60,'by':'forum_menu'}}
  inv_kim={'units':[
   {'sku':'Gee21123c','name':'[호랑이김치] 국산100% 포기김치 배추김치 2kg','kind':'food','category':'식품>김치/반찬/즉석요리>김치','grade':'C','cost':4905,'list_price':13210,'expires_at':now+15.5*3600},
   {'sku':'Gee21123c','name':'[호랑이김치] 국산100% 포기김치 배추김치 2kg','kind':'food','category':'식품>김치/반찬/즉석요리>김치','grade':'C','cost':7186,'list_price':13210,'expires_at':now+37.9*3600},
   {'sku':'Gee21123c','name':'[호랑이김치] 국산100% 포기김치 배추김치 2kg','kind':'food','category':'식품>김치/반찬/즉석요리>김치','grade':'C','cost':4982,'list_price':13210,'expires_at':now+33.4*3600},
  ]}
  out_k=run({'_inventory':inv_kim,'_now':now,'_quotes':q_kim},kit)
  assert out_k['written'] and '배추김치2kg C5,956' in out_k['stock'] and 'C8,405' not in out_k['stock'], out_k
  assert out_k['clearance'] and '배추김치2kg C 5,374' in out_k['clearance'], out_k
  # 1 clearance + 1 normal outlier -> regular card honestly shows normal outlier C8,405, clearance shows 5,374
  inv_k2={'units':[inv_kim['units'][0], inv_kim['units'][1]]}
  out_k2=run({'_inventory':inv_k2,'_now':now,'_quotes':q_kim},kit)
  assert out_k2['written'] and '배추김치2kg C8,405' in out_k2['stock'] and out_k2['clearance'] and '5,374' in out_k2['clearance'], out_k2
  # all clearance -> falls back to min of all units (C5,870)
  inv_k3={'units':[inv_kim['units'][0], dict(inv_kim['units'][1], expires_at=now+18*3600)]}
  out_k3=run({'_inventory':inv_k3,'_now':now,'_quotes':q_kim},kit)
  assert out_k3['written'] and '배추김치2kg C5,870' in out_k3['stock'], out_k3
  # multi-unit goods: cheapest unit floor (fresh 2h vs 24h held)
  inv_gd2={'units':[
   {'sku':'Ge7c7a1f6','name':'크리넥스 3겹 데코&소프트 와이드 35mX24롤','kind':'goods','grade':'B','cost':16020,'supplied_at':now-24*3600,'expires_at':None},
   {'sku':'Ge7c7a1f6','name':'크리넥스 3겹 데코&소프트 와이드 35mX24롤','kind':'goods','grade':'B','cost':16020,'supplied_at':now-2*3600,'expires_at':None},
  ]}
  out_g2=run({'_inventory':inv_gd2,'_now':now,'_quotes':{}},kit)
  assert out_g2['written'] and 'B18,840' in out_g2['stock'] and 'B20,865' not in out_g2['stock'], out_g2
  # I1 + M1: expired cheap unit and malformed zero/None/str/NaN cost unit must not drag card floor down or crash
  inv_exp_bad={'units':[
   {'sku':'Gee21123c','name':'배추김치 2kg','kind':'food','grade':'C','cost':3000,'expires_at':now-60},
   {'sku':'Gee21123c','name':'배추김치 2kg','kind':'food','grade':'C','cost':None,'expires_at':now+30*3600},
   {'sku':'Gee21123c','name':'배추김치 2kg','kind':'food','grade':'C','cost':'bad','expires_at':now+31*3600},
   {'sku':'Gee21123c','name':'배추김치 2kg','kind':'food','grade':'C','cost':4982,'expires_at':now+33.4*3600},
   {'sku':'Gee21123c','name':'배추김치 2kg','kind':'food','grade':'C','cost':7186,'expires_at':now+37.9*3600},
  ]}
  out_eb=run({'_inventory':inv_exp_bad,'_now':now,'_quotes':q_kim},kit)
  assert out_eb['written'] and '배추김치2kg C5,956' in out_eb['stock'], out_eb
 finally:
  if os.path.exists('card.test.json'): os.remove('card.test.json')
 return 'ok'
