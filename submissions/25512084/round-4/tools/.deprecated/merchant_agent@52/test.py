def test(run,kit):
 assert callable(run)
 r=run({'text':'존재하지 않는 상품'},kit)
 assert r.get('state') in ('input_required','completed')
