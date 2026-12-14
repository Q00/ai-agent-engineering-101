def test(run,k):
 r=run({'unit':'u-1','issued_at':10,'fixture':{'/api/inventory':{'units':[]},'/api/ledger?after=-450':[{'seq':1,'ts':9.5,'kind':'settle','data':{'shop':k.shop_url,'unit':'u-1'}}],'/api/ledger?after=1':[]}},k)
 assert r['ok'] and not r['present'] and r['covers_issue'] and r['exact'][0]['relative_s']==-0.5,r
