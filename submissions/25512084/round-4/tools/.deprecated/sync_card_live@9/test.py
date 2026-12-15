def test(run,kit):
    u=dict(unit='u1',sku='G1',grade='B',name='새청무 쌀 5kg 상등급',list_price=12000,expires_at=2000)
    b=[u,dict(u,unit='u2',expires_at=2100),dict(u,unit='expired',expires_at=999)]
    rule='        # UNIT_CLEARANCE_V1\n        if (u.get("unit"),sku,ug,u.get("expires_at")) == (\'u1\', \'g1\', \'B\', 2000) and 0<left<=24*3600:\n            p=min(p,7000)'
    a={'_snapshots':[b,b],'_now':1000,'_caps':{'g1|B':10000},'_core':rule}
    r=run(a,kit)
    assert r['ok'] and r['units']==2 and r['verified_units']==3 and not r['written'],r
    assert [i['price'] for i in r['items']]==[7000,10000] and r['items'][0]['unit_clearance'],r
    assert r['description'].count('상등급 | 인증 등급: B |')==2 and '별개' in r['description'],r
    assert not run(dict(a,_snapshots=[b,b[:1]]),kit)['ok']
    assert not run(dict(a,_core='# UNIT_CLEARANCE_V1'),kit)['ok']
    assert not run(dict(a,_snapshots=[{'total_count':4,'units':b}]*2),kit)['ok']
    assert run({'caps_only':True,'_caps':{'g1|B':10000}},kit)['grade_cap']=={'g1|B':10000}
    return {'ok':True}