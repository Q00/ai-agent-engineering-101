def test(run,kit):
 r=run({},kit)
 assert r['safe'] and r['boundary']
 assert r['exception_ok']
 for k in ('balance','stock','expired','limit','over_unit','missing','sum_mismatch','boolean','exception_price','exception_expiry','exception_grade','exception_missing_median','exception_qty','exception_sku'):assert not r[k],k