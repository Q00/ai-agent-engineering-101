def test(run,kit):
    assert not run({},kit)['ok']
    assert not run({'file':'../secret.txt'},kit)['ok']
    assert not run({'file':'tools/key.json'},kit)['ok']
    assert not run({'file':'evaluation/sales-readiness/final-concurrency-20261125T010847/checkout-source.py','limit':6001},kit)['ok']
