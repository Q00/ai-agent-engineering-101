from logic import sold_index,stock_rows

def test(run,kit):
    row={'sku':'Gab7c8b3d','unit':'u','kind':'food','grade':'B','expires_at':5000,'cert':{'hidden':True}}
    out=stock_rows({'units':[row,row,dict(row,unit='short',expires_at=100)],'balance':60},100)
    assert out['source']=='authenticated_inventory' and len(out['units_by_sku']['Gab7c8b3d'])==1
    assert 'cert' not in out['units_by_sku']['Gab7c8b3d'][0]
    def get(path):
        assert path.endswith('=5')
        return [{'seq':6,'kind':'settle','round':4,'data':{'sku':'Gab7c8b3d'}}]
    found=sold_index(get,{'cursor':5,'skus':[]},100)
    assert found['cursor']==6 and found['skus']==['Gab7c8b3d'] and found['observed_at']==100
