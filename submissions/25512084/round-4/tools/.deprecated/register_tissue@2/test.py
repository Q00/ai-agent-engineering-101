def test(run,kit):
 g=run.__globals__;f=g['transform'];s="CAP={}\nGRADE_CAP={}\nSYN={}\ndef f(u,now):\n left=float(u.get('expires_at',1e30))-now\n return left\n";n=f(s);ns={};exec(n,ns);assert ns['f']({'expires_at':None},0)>1e20;assert ns['GRADE_CAP'][('ge7c7a1f6','B')]==18765;assert f(n)==n;assert g['rows']({'body':{'units':[{'sku':'G'}]}})[0]['sku']=='G'
