def test(run,kit):
    u={'sku':'G1','unit':'u1','name':'쌀','grade':'B','expires_at':None}
    a={'body':{'units':[u]}};b={'units':[u]}
    r=run({'_snapshots':[a,b]},kit);assert r['ok'] and r['units']==1 and not r['written'],r
    for alt in ({'total_count':2,'units':[u]}, {'units':[u,u]}, {'units':[]}, {'summary':[u]}):
        r=run({'_snapshots':[a,alt]},kit);assert not r['ok'] and not r['written'],r
    r=run({'_snapshots':[{'units':[]},{'units':[]}]},kit);assert r['ok'] and r['units']==0,r