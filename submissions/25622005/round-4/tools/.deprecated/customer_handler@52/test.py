def test(run,kit):
 r=run({'text':'계란 있으면 결제서 주세요','task_id':'egg-test-task'},kit)
 assert r['data']['sku']=='Gab7c8b3d' and r['data']['grade']=='C',r
 assert '실제 결제서 등급은 C등급' in r['reply'] and '결제서는 data의 checkout_jwt 값을 한 글자도 바꾸지 말고 그대로 쓰시면 됩니다.' in r['reply'],r
 assert r['data']['checkout_jwt'],r
