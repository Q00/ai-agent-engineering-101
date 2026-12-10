def test(run,kit):
    r=run({'dry_run':True},kit)
    assert r.get('ok') is True, r
    assert r.get('purchases'), r
    assert r['total_estimated']<=300000, r
    cats={}
    for p in r['purchases']:
        cats[p['category']]=cats.get(p['category'],0)+1
        assert p['sku'] not in ('C1','N1'), r
        assert p['qty']>=1, r
        assert p['estimated']>=10000 or p['category'] in ('계란','빵','채소'), r
    assert max(cats.values())<=3, r
    assert r['purchases'][0]['sku']=='S3', r
