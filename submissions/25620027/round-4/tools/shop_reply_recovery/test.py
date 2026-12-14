from logic import constrain_price, PRICE_RELAX_AT

def test(run, kit):
    fees = {'market_fee_bps': 100, 'network_fee_credits': 210}
    unit = {'sku':'Gab7c8b3d','cost':7275,'list_price':12500,'kind':'food','grade':'B'}
    quote = {'grade_eligible':False,'owner_requested':7490,'owner_ceiling':7490,'grade_ceiling':7490,
             'price':7490,'floor':7712,'cost_with_supply_gas':7275}
    assert constrain_price(quote,unit,fees,PRICE_RELAX_AT)==quote
    legacy = {k:v for k,v in quote.items() if k!='owner_ceiling'}
    raised = constrain_price(legacy,unit,fees,PRICE_RELAX_AT)
    assert raised['grade_eligible'] and raised['price']>7490
    cheaper = {**unit,'cost':6000}
    with_headroom = constrain_price({**quote,'cost_with_supply_gas':6205},cheaper,fees,PRICE_RELAX_AT)
    assert with_headroom['grade_eligible'] and with_headroom['price']==7490
    assert with_headroom['grade_ceiling']==7490
    assert constrain_price({**quote,'grade_eligible':True},unit,fees,PRICE_RELAX_AT)['price']==7490
