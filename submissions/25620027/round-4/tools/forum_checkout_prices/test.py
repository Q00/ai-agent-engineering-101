from logic import checkout_prices
from pathlib import Path

def test(run,kit):
    unit={'sku':'G5c96ee78','unit':'unit1','kind':'food','grade':'B','cert':{'ok':True}}
    hold={**unit,'unit':'held'}
    no_cert={**unit,'unit':'unknown','cert':None}
    invalid={**unit,'unit':'over','grade':'C'}
    chain={'market_fee_bps':100,'network_fee_credits':420}
    def final(u,req,book,fees,*_):
        assert fees['network_fee_credits']==210 and req['qty']==1
        return {'price':2870}
    def read(p,d):
        return {'held':{'until':200}} if p.name=='checkout-reservations.json' else {}
    policy={'final_price':final,'monotonic_prices':lambda *_:None}
    fulfill={'sale_life':lambda *_:True,'read':read}
    visible=checkout_prices([unit,hold,no_cert,invalid],chain,{},None,policy,fulfill,None,Path('/fixture'),100)
    assert [(v['unit'],v['price']) for v in visible]==[('unit1',2870)]
    assert run({},kit)['mode']
