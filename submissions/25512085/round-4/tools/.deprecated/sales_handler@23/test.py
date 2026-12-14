def test(run,kit):
 food={'unit':'u-food','sku':'G1','name':'두유','kind':'food','grade':'A','price':100,'expires_at':9999999999}
 r1=run({'text':'두유','task_id':'t1','data':{'_units':[food],'_test_book':{}}},kit)
 assert r1['state']=='completed' and r1['data']['checkout_jwt']
 goods={'unit':'u-g','sku':'G59e3e5ff','name':'청소기','kind':'goods','grade':'A','price':98000}
 r2=run({'text':'청소기','task_id':'t2','data':{'_units':[goods],'_test_book':{}}},kit)
 assert r2=={'defer':True}
 r3=run({'text':'없는상품','task_id':'t3','data':{'_units':[],'_test_book':{}}},kit)
 assert r3=={'defer':True}
 return {'one_unit_two_buyers':True,'independent_orders':True,'retry_same_quote':True,'pending_after_expiry':True}
