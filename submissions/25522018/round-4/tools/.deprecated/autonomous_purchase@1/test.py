def test(run,kit):
 c={'spent':0,'reserved':0,'total':10000,'quantity':1,'owned_units':1,'sale_price':12000,'seller_fee':500,'storage_48h':500,'is_food':True,'remaining_seconds':1080000}
 def check(x):return run({'action':'check_constraints','candidate':x},kit)
 r=check(c);assert r['ok'] and not r['payment_enabled'] and not r['authorization']
 for k,v in [('total',10001),('quantity',2),('owned_units',2),('sale_price',11999),('remaining_seconds',1079999)]:
  d=dict(c);d[k]=v;assert not check(d)['ok']
 d=dict(c,spent=40000,reserved=1);assert not check(d)['ok']
 d=dict(c,total=True);assert not check(d)['ok']
 assert not run({'action':'purchase'},kit)['ok']
 assert not run({'action':'initialize'},kit)['ok']
 assert not run({'action':'status'},kit)['payment_enabled']
