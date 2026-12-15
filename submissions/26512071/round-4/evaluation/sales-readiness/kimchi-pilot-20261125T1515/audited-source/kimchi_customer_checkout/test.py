import time
class FakeKit:
    testing=True
    def sign_jwt(self,payload,role):
        assert role=='shop'
        assert payload['sku']=='G02f9f99c' and payload['qty']==1
        return 'fake.jwt.signature'

def test(run,kit):
    k=FakeKit(); base={'sku':'G02f9f99c','qty':1,'customer_ref':'cust-test','quote_id':'q-kimchi-test','price_credits':1000,'credit_wei':10**12,'expires_at':int(time.time())+120}
    r=run(base,k); assert r['ok'] and not r['authorized']
    bad=dict(base,sku='wrong'); assert run(bad,k)['ok'] is False
    r=run(dict(base,go=True),k); assert r['ok'] and r['authorized'] and r['jwt']=='fake.jwt.signature'
    assert r['payload']['sku']=='G02f9f99c' and r['payload']['qty']==1
