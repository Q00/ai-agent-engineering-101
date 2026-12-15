def test(run,kit):
    class T:
        testing=True
    r=run({},T())
    assert r=={'ok':True,'testing':True}
