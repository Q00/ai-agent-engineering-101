def test(run,kit):
 r=run({'sku':'G08f8a849','want':1,'tries':1,'max_cost':{'A':14886,'B':13860,'C':7778},'inventory_limit':80,'sku_limit':20},kit)
 assert 'attempts' in r and r['sku']=='G08f8a849'
 assert all('result' in x for x in r['attempts'])
