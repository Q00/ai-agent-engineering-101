def test(run, kit):
    r=run({'text':'재고 문의','data':{'category':'food'}} ,kit)
    assert 'reply' in r
