def test(run,k):
 a={'unit':'u-1','issued_at':10,'fixture':{'/api/ledger?after=-1':[{'seq':2}],'/api/ledger?after=0':[{'seq':1,'ts':9.5,'kind':'expire','data':{'units':['u-1']}},{'seq':2,'ts':11,'kind':'settle','data':{'unit':'u-2'}}]}}
 r=run(a,k);assert r['ok'] and r['covers_issue'] and r['exact'][0]['relative_s']==-.5,r
