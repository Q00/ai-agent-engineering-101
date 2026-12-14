def test(run,kit):
 import json
 out=run({'text':'둥굴레차','claimed_from':'regular','task_id':'t1'},kit)
 assert out.get('data',{}).get('price')==970
 assert out.get('data',{}).get('grade')=='B'
 assert '3%' in out.get('reply','')
 assert 'cert' in out.get('data',{}).get('checkout_jwt','') or out.get('data',{}).get('checkout_jwt')
 out2=run({'text':'둥굴레차','claimed_from':'newbie','task_id':'t2'},kit)
 assert out2.get('data',{}).get('price')==1000
 assert '3%' not in out2.get('reply','')
 assert 'cert_id' in json.dumps(out.get('data',{}),ensure_ascii=False) or out.get('data',{}).get('checkout_jwt')
 assert out.get('data',{}).get('checkout_jwt') and out2.get('data',{}).get('checkout_jwt')