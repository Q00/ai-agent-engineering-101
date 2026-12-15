def test(run,kit):
 r=run({'text':'생수 있어요?','data':{}},kit)
 assert r.get('reply') and r.get('state')=='input_required'
 assert not (r.get('data') or {}).get('checkout_jwt')
 assert 'SKU를 보내' not in r['reply']
