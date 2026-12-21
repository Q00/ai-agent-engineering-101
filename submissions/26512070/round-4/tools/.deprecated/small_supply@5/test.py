def test(run,kit):
 r=run({},kit)
 assert r['safe'] and r['boundary']
 for k in ('balance','stock','expired','limit','over_unit','missing','sum_mismatch','boolean'):assert not r[k],k