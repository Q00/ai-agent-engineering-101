from logic import CAPS, FRIDGE, DRYER, check, sales_anchor, rate_retry
from hashlib import sha256
from httpx import Response

def test(run, kit):
    assert list(CAPS.values())==[26000,100000,190000,400000,430000]
    chain={'credit_wei':100,'market_address':'market'}
    q={'quote':'test','goods':400000,'storage':0,'forum_fees':0,'total':400000,'units':[{'grade':'B'}],
       'pay':{'to':'market','wei':40000000,'data':'0x'+sha256(b'test').hexdigest()}}
    yes=lambda *args:True
    assert check(q,chain,CAPS[FRIDGE],yes) is None
    assert check(q,chain,CAPS[DRYER],lambda *args:False)=='wallet_floor'
    assert check({**q,'units':[{'grade':'C'}]},chain,CAPS[FRIDGE],yes)=='grade_rejected'
    assert check(q,chain,CAPS['G7f82f04e'],yes)=='price_cap'
    fridge={'state':'received','grade':'A','tx_hash':'test','units':['fridge-unit']}
    sale={'kind':'settle','ts':4321,'data':{'sku':FRIDGE,'unit':'fridge-unit','shop':'https://our-shop/'}}
    assert sales_anchor(fridge,[], 'ours',{'https://our-shop'}) is None
    assert sales_anchor(fridge,[sale], 'ours',{'https://our-shop'})==4321

    rate=Response(429,json={'wait':2})
    assert rate_retry(rate,'attempted',False,100,200)==2.8
    assert rate_retry(rate,'attempted',True,100,200) is None
    assert rate_retry(rate,'accepted',False,100,200) is None
    assert rate_retry(rate,'attempted',False,100,125) is None
