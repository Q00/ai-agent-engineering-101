def test(run, kit):
    x=run({'op':'register','epoch':1,'sku':'G3314c8d9','unit':'u-test','price':5415,'cost':2374,'fee':0,'now':100,'valid_until':1000},kit)
    assert x['ok'] and x['price']==5415
    y=run({'op':'get','epoch':1,'sku':'G3314c8d9','unit':'u-test','now':101},kit)
    assert y['ok'] and y['price']==5415
