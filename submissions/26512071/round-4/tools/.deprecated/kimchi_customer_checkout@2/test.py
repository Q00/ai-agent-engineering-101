import os,tempfile

def test(run,kit):
    base='evaluation/sales-readiness/kimchi-fixtures'; os.makedirs(base,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as d:
        import logic
        old=logic.STATE; logic.STATE=os.path.join(d,'state.json')
        class K:
            testing=False; name='kimchyoungman'; shop_url='https://shop.test'
            inventory={'units':[{'unit':'u1','sku':'G02f9f99c','grade':'A','available':True,'reserved':False,'cert':{'unit':'u1','sku':'G02f9f99c','shop':'kimchyoungman','sig':'s'}}]}
            def sign_jwt(self,payload,role):
                assert role=='shop' and payload['cert']==payload['unit']['cert']; return 'jwt'
        try:
            a={'sku':'G02f9f99c','qty':1,'customer_ref':'t1','quote_id':'q1','price_credits':14500,'credit_wei':'100','expires_at':9999999999,'claim':{'sku':'G02f9f99c','grade':'A'},'go':True}
            x=run(a,K()); assert x['state']=='SIGNED' and x['payload']['cert']==x['unit']['cert']
            assert run(a,K())['state']=='SIGNED'
        finally: logic.STATE=old