def test(run,kit):
 r=run({'text':'생수 있어요?','data':{}},kit)
 assert r.get('reply') and r.get('state') in ('completed','input_required')
 assert 'SKU를 보내' not in r['reply']
