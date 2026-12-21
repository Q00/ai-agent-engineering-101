def test(run,kit):
 analyze=run.__globals__['analyze']
 records=[{'ts':1,'result':[{'path':'/api/village','status':200,'body':{'in_town':[{'name':'테스트'}]}}]},{'ts':121,'result':[{'path':'/api/village','status':200,'body':{'in_town':[]}}]}]
 ledger=[{'seq':1,'kind':'settle','data':{'buyer':'테스트','sku':'x','tx_hash':'0x'+'a'*64}},{'seq':2,'kind':'settle','data':{'buyer':'테스트','sku':'x'}}]
 x=analyze(records,ledger)
 assert x['checks_by_gap']['60~299초']=={'n':1,'correct':0} and len(x['people']['테스트']['purchases'])==1
 assert '구매 증거가 아님' in x['method']
 assert run({},kit)['residents']>=0
