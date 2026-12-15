def test(run,kit):
    u={'sku':'G1','unit':'u1','name':'쌀','grade':'C','list_price':7700,'expires_at':4000.0}
    a={'body':{'units':[u]}};b={'units':[u]}
    r=run({'_snapshots':[a,b],'_now':1000},kit);assert r['ok'] and r['units']==1 and not r['written'],r
    for alt in ({'total_count':2,'units':[u]}, {'units':[u,u]}, {'units':[]}, {'summary':[u]}):
        r=run({'_snapshots':[a,alt],'_now':1000},kit);assert not r['ok'] and not r['written'],r
    r=run({'_snapshots':[{'units':[]},{'units':[]}]},kit);assert r['ok'] and r['units']==0,r
    src='        # UNIT_CLEARANCE_V1\n        if (u.get("unit"),sku,ug,u.get("expires_at")) == (\'u1\', \'g1\', \'C\', 4000.0) and 0<left<=24*3600:\n            p=min(p,3390)\n'
    both={'units':[u,dict(u,unit='u2',expires_at=8000.0)]}
    def check(body,now=1000,core=src):return run({'_snapshots':[body,body],'_core':core,'_now':now,'_caps':{'g1|C':4030}},kit)
    r=check(both);assert r['ok'] and not r['written'] and [(x['price'],x['qty'],x['min_expiry'],x.get('unit_clearance')) for x in r['items']]==[(3390,1,4000.0,True),(4030,1,8000.0,None)],r
    for body,now in ((both,-90000),({'units':[dict(u,expires_at=4001.0)]},1000),(both,4000)):
        r=check(body,now);assert r['ok'] and all(x['price']==4030 for x in r['items']),r
    assert not check(both,core=src.replace('p=min','p=max'))['ok']
