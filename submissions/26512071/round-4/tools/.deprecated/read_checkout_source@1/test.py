def test(run,kit):
    r=run({'file':'not-allowed','offset':0,'limit':10},kit); assert r['ok'] is False
    r=run({'file':'tools/.deprecated/shop_checkout_status@9/logic.py','offset':0,'limit':6000},kit)
    assert r['ok'] is True and isinstance(r['text'],str)
