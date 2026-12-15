def test(run,kit):
    def rule(k,p): return '        # UNIT_CLEARANCE_V1\n        if (u.get("unit"),sku,ug,u.get("expires_at")) == '+repr(k)+' and 0<left<=24*3600:\n            p=min(p,'+str(p)+')\n'
    a=rule(('u-e','g1','C',4000),3200); b=rule(('u-b','g2','B',5000),5000)
    rows=[{'unit':u,'sku':s,'grade':g,'expires_at':e,'name':n,'list_price':9000} for u,s,g,e,n in [('u-e','G1','C',4000,'1+등급란'),('u-b','G2','B',5000,'단팥빵'),('u-other','G2','B',5000,'단팥빵'),('u-old','G2','B',1000,'단팥빵')]]
    args={'_core':a+b,'_snapshots':[{'units':rows,'item_count':4}]*2,'_caps':{'g2|B':6508},'_now':1000}
    out=run(args,kit); assert out['ok'] and not out['written'] and out['units']==3
    assert sorted((x['price'],x.get('unit_clearance',False),x['qty']) for x in out['items'])==[(3200,True,1),(5000,True,1),(6508,False,1)]
    assert '인증 등급: C' in out['description'] and '1+등급란' in out['description']
    assert run(dict(args,_core=a),kit)['ok'] and run(dict(args,_core=''),kit)['ok']
    assert not run(dict(args,_core=a+a),kit)['ok']
    assert not run(dict(args,_core=a+'# UNIT_CLEARANCE_V1'),kit)['ok']
    assert not run(dict(args,_snapshots=[rows,rows[:-1]]),kit)['ok']
