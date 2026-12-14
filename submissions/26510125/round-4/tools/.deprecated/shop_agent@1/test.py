def test(run, kit):
    r=run({'text':'토퍼 있나요?'},kit)
    assert '29,900' in r['reply']
    assert r['state']=='input_required'
