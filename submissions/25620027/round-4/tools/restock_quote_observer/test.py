from logic import selling_verdicts

def test(run,kit):
    sku='Gab7c8b3d'
    rows=[{'sku':sku,'grade':'B','price':7490},{'sku':sku,'grade':'C','price':3300}]
    units=[{'grade':'B','cost':5500,'expires_at':10000},{'grade':'B','cost':9500,'expires_at':10000},
           {'grade':'C','cost':4100,'expires_at':10000},{'grade':'A','cost':5500,'expires_at':10000}]
    fees={'market_fee_bps':100,'network_fee_credits':420}
    values=selling_verdicts(units,sku,{'kind':'food'},rows,fees,1000)
    assert [x['verdict'] for x in values]==['eligible_at_configured_price','under_economic_floor',
                                          'under_economic_floor','no_configured_sale_price']
    assert values[0]['supply_gas_share_credits']==52 and values[0]['planned_sale_credits']==7490
    assert values[0]['expected_net_credits']>0 and values[1]['economic_floor_credits']>7490
    assert selling_verdicts([{**units[0],'expires_at':2800}],sku,{'kind':'food'},rows,fees,1000)[0]['verdict']=='unsellable_life'
