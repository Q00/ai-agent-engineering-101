def test(run, kit):
    if kit.testing:
        return {'ok':True}
    result=run({},kit)
    assert result.get('status')==200
    return {'ok':True,'matches':len(result.get('matches',[]))}
