def test(run, kit):
    import httpx
    raw=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15).json()
    units=raw if isinstance(raw,list) else raw.get('inventory',raw.get('items',raw.get('units',[])))
    assert units
    sku=str(units[0].get('sku'))
    a=run({'text':sku+' 구매 checkout'},kit)
    assert 'data' in a and 'checkout_jwt' in a['data']
    assert a['state']=='completed'