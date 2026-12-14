def test(run,kit):
    r=run({'text':'김치 추천'},kit)
    assert r['state'] in ('input_required','completed')
    assert r['reply']
