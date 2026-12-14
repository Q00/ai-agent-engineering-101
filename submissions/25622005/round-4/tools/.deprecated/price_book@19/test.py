def test(run,kit):
 import time,logic,math
 now=time.time(); es=[{'ts':now-1000,'data':{'grade':'B','amount':7500}},{'ts':now-2000,'data':{'grade':'B','amount':7500}}]
 normal={'grade':'B','cost':6000,'expires_at':now+200000,'supplied_at':now-50*3600}
 exp20={'grade':'B','cost':6000,'expires_at':now+72000,'supplied_at':now-3600}
 exp10={'grade':'B','cost':6000,'expires_at':now+36000,'supplied_at':now-3600}
 f,p,c=logic.calc_price(normal,8000,es,0,now)
 assert not c and f==math.ceil((6000+210+100)/.99) and p>=f
 f2,p2,c2=logic.calc_price(exp20,8000,es,0,now)
 assert c2 and f2==math.ceil((6000+210)/.99) and p2>=f2
 f3,p3,c3=logic.calc_price(exp10,8000,es,0,now)
 assert c3 and f3==425
 expired_old={'grade':'B','cost':6000,'expires_at':now+200000,'supplied_at':now-100*3600}
 assert not logic.calc_price(expired_old,8000,[],0,now)[2]
 r=run({},kit); assert r.get('ok'),r