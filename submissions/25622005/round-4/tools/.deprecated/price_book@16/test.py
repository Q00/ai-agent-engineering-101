def test(run,kit):
 import time,logic
 now=time.time()
 u_norm={'grade':'B','cost':6000,'expires_at':now+200000,'acquired_at':now-3600}
 u_exp20={'grade':'B','cost':6000,'expires_at':now+72000,'acquired_at':now-3600}
 f1,p1,c1=logic.calc_price(u_norm,8000,[],1,now,100)
 f2,p2,c2=logic.calc_price(u_exp20,8000,[],1,now,100)
 assert not c1 and c2, (c1,c2)
 assert f2==425 and p2<p1, (f2,p2,p1)
 r=run({},kit); assert r.get('ok'),r; assert r.get('min_profit')==100