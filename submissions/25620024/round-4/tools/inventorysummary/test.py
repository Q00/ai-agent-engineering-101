def test(run, kit):
    s = run.__globals__['summarize']
    r = s([{'sku':'a','name':'쌀','expires_at':200},{'sku':'a','name':'쌀','expires_at':300},{'sku':'b','name':'콩','expires_at':100}],100)
    assert r['sku_count']==1 and r['items'][0]['units']==2