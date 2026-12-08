def test(run,kit):
 r=run({},kit);assert '2' in r['reply'] and 'B등급' in r['reply'] and 'data' not in r
 f=run.__globals__['info'];import time
 u={'sku':'G159be1f8','name':'취나물','grade':'B','cost':99999,'list_price':3950,'expires_at':time.time()+90000};c={'sku':'G159be1f8','name':'취나물'}
 assert '조건을 확인하지 못' in f('취나물 B등급 결제서는 필요 없습니다',[u],[c])['reply']
 assert '재고를 확인하지 못' in f('취나물 C등급 결제서는 필요 없습니다',[u],[c])['reply']
 assert '하나씩' in f('취나물 말고 결제서 없이',[u],[c])['reply']
