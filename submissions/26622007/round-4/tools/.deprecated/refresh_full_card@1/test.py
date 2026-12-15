def test(run,kit):
 import json,os
 inv={'units':[{'sku':'A1','name':'우유 24팩','grade':'B','cost':1000},{'sku':'A1','name':'우유 24팩','grade':'B','cost':1100},{'sku':'B2','name':'쌀 5kg','grade':'C','cost':2000}]}
 try:
  out=run({'_inventory':inv},kit)
  card=json.load(open('card.test.json',encoding='utf-8'))
  assert out['written'] and out['shown']==2 and out['left_out']==0
  assert '우유 24팩 B' in card['description'] and '쌀 5kg C' in card['description']
 finally:
  if os.path.exists('card.test.json'): os.remove('card.test.json')
