import math

def test(run,kit):
 assert math.ceil((3754*1.13+210)/0.99)==4497
 assert math.ceil((6065*1.13+210)/0.99)==7135
 assert math.ceil((2415*1.13+210)/0.99)==2969
 r=run({},kit)
 assert r['ok']
 assert r['card']['roles']==['shop']
