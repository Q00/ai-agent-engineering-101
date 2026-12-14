from logic import bind
import httpx
from pathlib import Path

def test(run,kit):
    egg='Gab7c8b3d'
    units=[{'grade':'A','cost':1000},{'grade':'C','cost':1000}]
    audit=[]
    def post(body):
        return httpx.Response(402,json={'quote':'fiction','units':units})
    def record(root,event):
        audit.append(event)
    def deny(*args):
        return False,'egg_mixed_profit_not_positive'
    got=bind(Path('.'),post,lambda:100,set(),{},False,99,{},set(),lambda *a:{},
             record,deny,lambda *a:-100)
    assert got({'sku':egg,'qty':2}).status_code==422
    assert audit[-1]['grades']==['A','C'] and audit[-1]['egg_expected_credits']==-100
    allow=bind(Path('.'),post,lambda:100,set(),{},False,99,{},set(),lambda *a:{},
               record,lambda *a:(True,None),lambda *a:100)
    assert allow({'sku':egg,'qty':2}).status_code==402
    assert audit[-1]['accepted'] and audit[-1]['egg_expected_credits']==100
    fish='G0d8316fb'
    response=httpx.Response(200,json={'sku':fish,'units':[{'unit':'fixture','grade':'B','expires_at':100+8*3600}]})
    delivery=bind(Path('.'),lambda _:response,lambda:100,set(),{},False,99,None,{fish},lambda *a:{},record,deny,lambda *a:0)
    assert delivery({'quote':'fiction','tx_hash':'fixture'}).status_code==200
    assert audit[-1]['event']=='delivery' and audit[-1]['short_fish_lot'] is True
