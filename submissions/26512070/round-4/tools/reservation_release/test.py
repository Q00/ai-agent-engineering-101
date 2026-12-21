def test(run,kit):
    import os,json,tempfile,time
    os.makedirs('data/reservations',exist_ok=True)
    p='data/reservations/test_old.json'
    with open(p,'w') as f: json.dump({'state':'reserved','unit':'u-test'},f)
    os.utime(p,(time.time()-8000,time.time()-8000))
    r=run({},kit)
    assert 'u-test' in r['released']
    assert not os.path.exists(p)
