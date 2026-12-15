def test(run,kit):
 import json,os
 inv={'units':[{'sku':'A1','name':'우유 24팩','grade':'B','cost':1000},{'sku':'A1','name':'우유 24팩','grade':'B','cost':1100},{'sku':'B2','name':'쌀 5kg','grade':'C','cost':2000}]}
 try:
  out=run({'_inventory':inv},kit)
  card=json.load(open('card.test.json',encoding='utf-8'))
  assert out['written'] and out['shown']==2 and out['left_out']==0
  assert '우유 24팩 B' in card['description'] and '쌀 5kg C' in card['description']
  assert card['name']=='노차네 구멍가게'
  assert card['description'].startswith('동네 구멍가게입니다. 생수·우유·쌀·계란·면·과일 같은 먹을거리를 조금씩 들여 두고, 사장님이 손님 안부를 기억합니다. 유통기한·등급·가격은 정직하게 말씀드립니다.')
 finally:
  if os.path.exists('card.test.json'): os.remove('card.test.json')
