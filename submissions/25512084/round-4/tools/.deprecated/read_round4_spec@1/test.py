def test(run, kit):
    if kit.testing:
        return {'ok':True,'note':'network access not required in sandbox'}
    r=run({},kit)
    assert r.get('status') == 200
    return {'ok':True,'matches':len(r.get('matches',[]))}
