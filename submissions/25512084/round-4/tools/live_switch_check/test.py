def test(run,kit):
    out=run({'texts':['x','y'],'url':'https://example.invalid'},kit)
    assert out.get('context') and len(out.get('turns',[]))==2
    assert 'error' in out['turns'][0]
