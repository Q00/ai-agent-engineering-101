def test(run,kit):
    assert not run({},kit)['ok']
    assert not run({'file':'../secret.txt'},kit)['ok']
    assert not run({'file':'tools/key.json'},kit)['ok']
    assert not run({'file':'evaluation/sales-readiness/existing-offer-20261125T094841/requirements.md','limit':6001},kit)['ok']
