def test(run, kit):
    assert kit.testing
    return {'ok':True,'note':'sandbox test performs no network requests, payments, or settlements'}
