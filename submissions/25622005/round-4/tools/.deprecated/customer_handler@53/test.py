def test(run,kit):
 r=run({'text':'계란 20구 B등급 결제서 주세요','task_id':'egg-test-task'},kit)
 assert r['data']['sku']=='Gab7c8b3d' and r['data']['grade']=='B' and r['data']['price']==8193,r
 assert '8,193원' in r['reply'] and '실제 결제서 등급은 B등급' in r['reply'] and '결제서는 data의 checkout_jwt 값을 한 글자도 바꾸지 말고 그대로 쓰시면 됩니다.' in r['reply'],r
 assert r['data']['checkout_jwt'],r
 r2=run({'text':'방금 결제가 안 됐습니다. 새 결제서 주세요','task_id':'egg-test-task'},kit)
 assert r2['data']['grade']=='B' and r2['data']['price']==8193,r2
