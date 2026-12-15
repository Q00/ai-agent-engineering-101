import json, os
from pathlib import Path

def test(run,kit):
    Path('card.json').write_text(json.dumps({'products':[{'sku':'rice','grade':'A','price':1000}]}))
    Path('inventory.json').write_text(json.dumps([{'sku':'rice','grade':'A','cost':100,'quantity':1}]))
    r=run({'data':{'sku':'rice','grade':'A','qty':1,'price':1000,'confirm':True},'task_id':'t1'},kit)
    assert r['state']=='completed' and r['data']['checkout_jwt'] and r['data']['sha256']
    r=run({'data':{'sku':'rice','grade':'A','qty':1,'price':999,'confirm':True},'task_id':'t2'},kit)
    assert r['state']=='rejected'
