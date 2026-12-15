def test(run,kit):
 r=run({'text':'생수 있어요?','data':{},'context_id':'test-context'},kit)
 assert r.get('reply') and r.get('state')=='input_required'
 assert not (r.get('data') or {}).get('checkout_jwt')
 r=run({'text':'두부 구매할게요','context_id':'unknown-test-context-2'},kit)
 assert r['state']=='input_required' and not (r.get('data') or {}).get('checkout_jwt')
 r=run({'text':'네','context_id':'unknown-test-context'},kit)
 assert r['state']=='input_required' and not (r.get('data') or {}).get('checkout_jwt')
