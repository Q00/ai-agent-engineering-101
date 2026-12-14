def test(run, kit):
    import httpx
    from pathlib import Path
    from logic import bind

    r=run({'op':'price_fixture','unit':{'sku':'G045659e8','grade':'B','cost':8357},'metadata':{'kind':'food','list_price':11500},'market':{'market_fee_bps':100,'network_fee_credits':420},'qty':1,'medians':{'G045659e8':'7590'}}, kit)
    assert r['floor']==9035
    assert r['decision']=='floor_above_market'

    products = {'Gab7c8b3d': {'kind':'food','list_price':12000},
                'G82c2dc86': {'kind':'food','list_price':12000},
                'G02f9f99c': {'kind':'food','list_price':12000},
                'G045659e8': {'kind':'food','list_price':12000}}
    fees = {'market_fee_bps':100,'network_fee_credits':420}
    medians = {sku: 7766 for sku in products}
    marker = 'r4_egg_economic_requote_qty'
    first = {'cost': 9000,'grade':'A'}
    second = {'cost': 7300,'grade':'A'}

    def quote(sku, units, enforce=True):
        def post(_):
            return httpx.Response(402,json={'quote':'fixture','units':units})
        guarded = bind(Path('/in-memory-fixture/unsaved'),post,1000,lambda:1000,products,
                       fees,medians,{},enforce=enforce)
        return guarded({'sku':sku,'qty':len(units)})

    result = quote('Gab7c8b3d',[first,second])
    assert result.status_code == 422 and result.extensions[marker] == 1
    assert 'r4_egg_economic_requote_qty' not in result.json()
    fish = quote('G82c2dc86',[first,second])
    assert fish.status_code == 422 and fish.extensions[marker] == 1
    assert marker not in quote('G82c2dc86',[first,{**second,'grade':'C'}]).extensions
    assert marker not in quote('G82c2dc86',[first,first]).extensions
    assert quote('G82c2dc86',[second,second]).status_code == 402
    kimchi = quote('G02f9f99c',[first,second])
    assert kimchi.status_code == 422 and kimchi.extensions[marker] == 1
    assert marker not in quote('G045659e8',[first,second]).extensions
    assert marker not in quote('Gab7c8b3d',[first,{**second,'grade':'C'}]).extensions
    assert marker not in quote('Gab7c8b3d',[first,first]).extensions
    assert quote('Gab7c8b3d',[first,second],False).status_code == 402
    assert quote('Gab7c8b3d',[second,second]).status_code == 402
