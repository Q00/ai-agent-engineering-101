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
  assert not run({'_inventory':{'units':units},'stock':{'S0':{'A':100}}},kit)['written']
 finally:
  if os.path.exists('card.test.json'): os.remove('card.test.json')
