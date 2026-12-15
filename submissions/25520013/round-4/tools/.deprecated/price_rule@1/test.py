def test(run,kit):
    import time
    now=time.time(); stock={'units':[{'unit':'a','sku':'S','cost':1000,'grade':'C'},{'unit':'d','sku':'T','cost':1000,'grade':'C'},{'unit':'b','sku':'S','cost':1000,'grade':'C','expires_at':now+20*3600},{'unit':'c','sku':'S','cost':1000,'grade':'C','expires_at':now+5*3600},{'unit':'e','sku':'S','cost':1000,'grade':'A'}]}
    cat={'S':{'list_price':3000},'T':{'list_price':3000}}
    tr={'prices':{'S':{'C':{'median':2000,'p25':1800,'n':4}},'T':{'C':{'median':1100,'p25':1000,'n':2}}}}
    x=run({'dry':True,'fixture':{'stock':stock,'catalog':cat,'trend':tr}},kit)
    assert x['a']['price']==1800 and x['a']['rule']=='market25'
    assert x['d']['price']==1330 and x['d']['rule']=='market25'
    assert x['b']['rule']=='expiry24' and x['c']['rule']=='expiry8' and x['e']['rule']=='formula'