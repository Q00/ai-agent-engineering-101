def test(run,kit):
    x=run({'text':'재고 있나요?'},kit)
    assert 'reply' in x
    assert x['state'] in ('input_required','completed')
