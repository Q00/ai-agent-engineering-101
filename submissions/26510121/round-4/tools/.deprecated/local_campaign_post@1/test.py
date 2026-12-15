def test(run, kit):
    x=run({'kind':'flash','sku':'G3314c8d9','unit':'u-test','epoch':1,'now':101,'valid_until':1000,'text':'테스트 flash'},kit)
    assert x['ok'] and x['dry_run'] and x['price']==5415
