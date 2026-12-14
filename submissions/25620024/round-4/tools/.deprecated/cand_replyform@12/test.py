def test(run,kit):
    r=run({'candidates':[{'sku':'a','pack_qty':6},{'sku':'b','pack_qty':7}], 'quantity_max':6},kit)
    assert len(r['candidates'])==1 and r['candidates'][0]['sku']=='a'
    r=run({'candidates':[{'sku':'a','pack_qty':20}], 'approx_quantity':10},kit)
    assert r['candidates']==[]
    r=run({'text':'문의'},kit)
    assert r['text']=='문의'
