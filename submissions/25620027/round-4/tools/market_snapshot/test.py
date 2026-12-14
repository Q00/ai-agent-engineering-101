from logic import snapshot,CARDS,O,F
from pathlib import Path
import tempfile,json

def test(run,kit):
    base=Path('state/_test'); base.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as d:
        root=Path(d); cards={p:{'name':p} for p in CARDS}; cards[O].update(description='Request a new one after 20 s',skills=[{'description':'a new one after 88 s'}]); posts=[{'id':1,'role':'market','text':'시작'}]
        bodies={**cards,F:{'posts':posts},'/api/catalog':[{'sku':'X','name':'볼펜','category':'문구'}],'/api/inventory':{'balance':900,'units':[{'sku':'X','unit':'U','cost':10}]},'/api/restock':{'open':True,'opens_at':5,'closes_at':10}}
        def get(path,auth=False):
            assert auth==(path=='/api/inventory'); return bodies[path]
        def read(name): return json.loads((root/name).read_text())
        first=snapshot(root,7,get); assert not first['changes'] and not first['errors'] and first['close_at'] is None
        cards[O]['description']='Request a new one after 37 s'; posts.extend([posts[0],{'id':2,'role':'market','text':'회차 안내'},{'id':3,'role':'shop','text':'광고'}]); second=snapshot(root,8,get)
        assert second['changes']==[dict(source=O,field='ORDER_GAP',before=20,after=37),dict(source=F,field='notice',before=None,after='회차 안내',id=2)]
        assert read('catalog_index.json')['items']['X']['name']=='볼펜'
        stock=read('stock.json'); assert stock['balance']==900 and stock['units_by_sku']['X'][0]['unit']=='U' and stock['supply']['closes_at']==10
        del bodies['/api/inventory']; third=snapshot(root,9,get); assert third['changes']==[] and third['balance']==900 and '/api/inventory' in third['errors']
    return True
