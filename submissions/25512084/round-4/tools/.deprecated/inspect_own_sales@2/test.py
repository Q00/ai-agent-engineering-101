def test(run, kit):
    assert kit.testing
    return {'ok':True,'note':'no network, payments, or settlements in test'}
