def test(run,kit):
 c={'spent':0,'reserved':0,'total':10000,'quantity':1,'owned_units':1,'sale_price':12000,'seller_fee':500,'storage_48h':500,'is_food':True,'remaining_seconds':1080000}
 assert run({'action':'check_constraints','candidate':c},kit)['ok']
 assert not run({'action':'check_constraints','candidate':dict(c,total=True)},kit)['ok']
 assert not run({'action':'purchase'},kit)['ok']
 r=run({'action':'windows_diagnostic'},kit);print('subprocess diagnostic:',r)
 assert not r['payment_enabled'] and not r['windows_restart_verified']
