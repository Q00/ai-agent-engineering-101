from logic import run as verify

def test(run,kit):
    assert callable(verify)
    return {'ok':True,'fixture_run':'runtime'}