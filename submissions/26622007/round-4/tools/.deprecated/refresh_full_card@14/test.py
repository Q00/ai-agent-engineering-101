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
 return 'ok'
