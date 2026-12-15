def test(run,kit):
    assert run({},kit)['ok'] is False
    assert run({'file':'../secret.txt'},kit)['ok'] is False
    assert run({'file':'tools/key.json'},kit)['ok'] is False
    assert run({'file':'evaluation/sales-readiness/existing-offer-20251125T094841/requirements.md','limit':6001},kit)['ok'] is False
    assert run({'file':'evaluation/sales-readiness/existing-offer-20251125T094841/requirements.md','offset':-1},kit)['ok'] is False
    assert run({'file':'evaluation/sales-readiness/existing-offer-20251125T094841/requirements.md','offset':'0'},kit)['ok'] is False
