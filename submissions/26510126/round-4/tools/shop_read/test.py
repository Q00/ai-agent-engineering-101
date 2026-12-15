def test(run,kit):
 assert run({'paths':[]},kit)=={}
 p='/api/inventory'; r=run({'paths':[p],'skus':['no-matching-test-sku']},kit)[p]; assert r['status']==200 and r['data']['units']==[] and 'restock' in r['data']
 for p in ('/api/shop/inventory','/api/stock','/api/inventory/'):
  r=run({'paths':[p],'skus':['no-matching-test-sku']},kit)[p]; assert r['status']==200 and r['actual_path']=='/api/inventory' and r['data']['units']==[]
 p='/api/catalog'; r=run({'paths':[p],'terms':['요 거트'],'limit':2},kit)[p]; assert r['status']==200 and 1<=len(r['data'])<=2
 p='/api/ledger?after=114739'; r=run({'paths':[p],'own_settlements':True,'limit':50},kit)[p]; assert r['status']==200 and r['data']['scanned_through']>=114740 and any(x['seq']==114740 and x['amount']==46860 for x in r['data']['settlements'])
 p='/api/this-path-should-not-exist-404-test'; r=run({'paths':[p]},kit)[p]; assert r['status']==404 and r['error']=='not_found' and r['attempts']==1 and r['path']==p
