import os, json

def test(run, kit):
    r=run({'action':'add','sku':'TEST','item':'테스트','buyer':'손님','quantity':1},kit)
    assert r['ok'] and r['added']['sku']=='TEST'
    r=run({'action':'list'},kit)
    assert any(x['sku']=='TEST' for x in r['orders'])
