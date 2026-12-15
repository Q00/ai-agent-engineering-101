def test(run,kit):
 r=run({'text':'생수 있어요?','data':{},'context_id':'t'},kit)
 assert r.get('state')=='completed'
 assert (r.get('data') or {}).get('checkout_jwt')
 assert '등급' in r.get('reply','') and '보증' in r.get('reply','')
