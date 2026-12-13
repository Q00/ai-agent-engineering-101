import math
def test(run,kit):
    for c,p in [(3754,4497),(6065,7135),(2415,2969),(2819,3430),(2500,3066),(3062,3708)]:
        assert math.ceil((c*1.13+210)/0.99)==p
    r=run({},kit); assert r['ok']; assert r['card']['roles']==['shop']
