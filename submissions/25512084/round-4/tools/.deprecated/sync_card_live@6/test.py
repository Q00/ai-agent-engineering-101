def test(run,kit):
    u=lambda i:{'sku':'G1','unit':str(i),'grade':'B','name':'쌀','list_price':100,'expires_at':None}
    body=lambda rows:{'total_count':3,'items':rows,'sku_summary':[{'sku':'G1'}]}
    pages={'30:0':body([u(1),u(2)]),'30:1':body([]),'14:0':body([u(1),u(2)]),'14:1':body([u(3)])}
    r=run({'_pages':pages},kit)
    assert r['ok'] and r['units']==3 and r['items'][0]['qty']==3 and not r['written'],r
    r=run({'_pages':{'*:0':body([u(1),u(2)]),'*:1':body([u(2)])}},kit)
    assert not r['ok'] and not r['written'],r
    r=run({'_pages':{'*:0':{'total_count':0,'items':[]}}},kit)
    assert r['ok'] and r['units']==0,r