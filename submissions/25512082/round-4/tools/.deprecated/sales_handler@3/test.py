def test(run,kit):
 r=run({'text':'G0176d541 1개 8900 구매 확정','sku':'G0176d541','grade':'B','qty':1,'price':8900,'confirm':True,'intent':True},kit)
 assert r.get('error')=='test mode: issuance disabled'
 r=run({'text':'가격 999999 구매 확정','sku':'G0176d541','grade':'B','qty':1,'price':999999,'confirm':True,'intent':True},kit)
 assert r.get('error')=='test mode: issuance disabled'
 assert run({'text':'구매 확정','sku':'G0176d541','grade':'D','qty':1,'price':8900,'confirm':True,'intent':True},kit).get('defer') is True
 assert run({'text':'G0176d541 1개 구매','sku':'G0176d541','grade':'B','qty':1,'price':8900,'intent':True},kit).get('state')=='input_required'
