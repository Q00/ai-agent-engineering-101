import json

def test(run,kit):
    with open('card.json','w',encoding='utf-8') as f:
        json.dump({'products':[{'sku':'G0176d541','grade':'A','quantity':1}], 'extra':'keep'},f)
    r=run({},kit)
    assert r['published']
    assert len(r['card']['products'])==1
    assert r['card']['products'][0]['sku']=='G0176d541'
    assert r['card']['extra']=='keep'
