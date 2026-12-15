def test(run, kit):
    r=run({'text':'상담 부탁해요'},kit)
    assert r.get('defer') is True
    return 'ok'
