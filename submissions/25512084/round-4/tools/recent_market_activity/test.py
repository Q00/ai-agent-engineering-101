def test(run, kit):
    cat={'items':[{'sku':'g','kind':'goods'},{'sku':'f','kind':'food'}]}
    entries=[{'kind':'settle','data':{'sku':'g','grade':'B','amount':x}} for x in (1000,1200)]
    entries += [{'kind':'settle','data':{'sku':'f','grade':'A','amount':400}}, {'kind':'settle','data':{'sealed':True}}, {'kind':'order','data':{'item':{'sku':'g'}}}]
    a=run({'kind':'goods','sample':False,'_ledger':entries,'_catalog':cat},kit)
    r=a['recent_products'][0]
    assert a['observed_skus']==1 and not a['ledger_sample'] and r['sku']=='g' and r['orders_seen']==1 and r['settlement_price']==1200 and r['grade_prices']['B']=={'n':2,'median':1100}
    b=run({'_ledger':entries,'_catalog':cat},kit)
    assert b['observed_skus']==2 and len(b['ledger_sample'])==5
    return {'ok':True}
