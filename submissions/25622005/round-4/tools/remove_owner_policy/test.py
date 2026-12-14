def test(run,kit):
 import json
 with open('owner_policy.json','w',encoding='utf8') as f: json.dump([{'topic':'test','instruction':'x'},{'topic':'keep','instruction':'y'}],f)
 r=run({'topic':'test'},kit)
 assert r['removed']==1 and len(r['policy'])==1