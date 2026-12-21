def test(run,kit):
 r=run({'_inventory':{'units':[{'sku':'x','grade':'C','cost':10,'supplied_at':1}]}},kit)
 assert r['count']==1 and r['groups']['x/C']['cost_min']==10
