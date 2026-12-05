def test(run,kit):
 r=run({'text':'채소 재고 있나요?','data':{}},kit); assert r.get('state') in ('input_required','completed') or r.get('defer')
