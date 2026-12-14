def test(run,kit):
 import time,logic
 now=time.time()
 es=[{'ts':now-1000,'data':{'grade':'B','amount':7500}},{'ts':now-2000,'data':{'grade':'B','amount':7500}}]
 u_norm={'grade':'B','cost':6000,'expires_at':now+200000,'supplied_at':now-3600}
 u_exp20={'grade':'B','cost':6000,'expires_at':now+72000,'supplied_at':now-3600}
 u_old50={'grade':'B','cost':6000,'expires_at':now+200000,'supplied_at':now-50*3600}
 f1,p1,c1=logic.calc_price(u_norm,8000,es,1,now,100)
 f2,p2,c2=logic.calc_price(u_exp20,8000,es,1,now,100)
 f3,p3,c3=logic.calc_price(u_old50,8000,es,1,now,100)
 assert not c1 and c2 and c3, (c1,c2,c3)
 assert p1<7500 and p1>=f1, (p1,f1)
 assert f2==425 and p2<p1, (f2,p2,p1)
 assert f3==425 and p3<p1, (f3,p3,p1)
 r=run({},kit); assert r.get('ok'),r; assert r.get('min_profit')==100