def test(run,kit):
 r=run({'text':'계란 있으면 결제서 주세요','task_id':'egg-test-task'},kit)
 assert isinstance(r,dict) and 'data' in r and r['data'].get('sku')=='Gab7c8b3d' and r['data'].get('grade')=='C',r
 assert isinstance(r['data'].get('checkout_jwt'),str) and r['data']['checkout_jwt'],r
