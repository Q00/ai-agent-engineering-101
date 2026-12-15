from logic import summarize

def test(run,kit):
    for n in (0,3001,True):
        try: run({'limit':n},kit); assert False
        except ValueError: pass
    rows=[{'seq':1,'kind':'settle','data':{'sku':'x','price':5}},{'seq':2,'kind':'settle','data':{'sealed':'hash'}}]
    cat=[{'sku':'x','name':'침대'}]
    a=summarize(rows,cat,['침대']); assert a['top'][0]['count']==1 and a['sealed_settlements']==1
    assert not summarize(rows,cat,['계란'])['top']