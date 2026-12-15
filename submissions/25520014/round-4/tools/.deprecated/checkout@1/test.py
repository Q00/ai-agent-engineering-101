def test(run, kit):
    assert callable(run)
    assert run({'text':'안녕하세요'},kit).get('state') in ('completed',None)
