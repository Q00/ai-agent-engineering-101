import json
from logic import counts,unique

def test(run,kit):
    a,b='Gab7c8b3d','G42d033fd'
    assert unique([a,b,a])==[a,b]
    assert counts([a,b],[{'sku':a.lower()},{'sku':'G159be1f8'}])=={a:1,b:0}
    rows=[f'G{i:08x}' for i in range(20)]
    assert len(json.dumps({'qty':counts(rows,[])}))<600
