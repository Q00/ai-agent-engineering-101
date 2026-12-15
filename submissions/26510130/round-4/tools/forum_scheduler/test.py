def test(run,kit):
 p=run.__globals__['plan']
 a=p({}, {'fresh':['쌀 B 200시간 9000원']},2000)
 assert a['due'] and a['kind']=='fresh' and len(a['text'])<=160
 b=p({'last_at':1000,'next_index':1},{'clearance':['김치 C 3시간 1000원']},2000)
 assert not b['due'] and b['kind']=='clearance'
 assert p({}, {},2000)['text'] is None
