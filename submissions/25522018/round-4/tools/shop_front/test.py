def test(run, kit):
    import httpx, tempfile, os, json, base64, hashlib
    g = run.__globals__
    olddb = g['DB']; oldget = httpx.get; oldpost = httpx.post
    oldsign = kit.sign_jwt
    class R:
        status_code = 200
        def __init__(self, x): self.x = x
        def raise_for_status(self): pass
        def json(self): return self.x
    cat = [{'sku':'G1234abcd','name':'Desk Mat','list_price':6900}]
    owns = {'units':[{'sku':'G1234abcd','unit':'U001','kind':'goods','expires_at':None,'grade':'A','cert':{'cert':{'sku':'G1234abcd','unit':'U001'},'sig':'x'}}]}
    def get(url, **kw): return R(cat if url.endswith('catalog') else owns)
    with tempfile.TemporaryDirectory() as d:
        g['DB'] = os.path.join(d, 'r.sqlite')
        httpx.get = get
        try:
            no = run({'text':'buy G1234abcd', 'data':{'quantity':2}},kit)
            assert 'exactly one' in no['reply']
            none = run({'text':'buy G87654321'},kit)
            assert 'exact' in none['reply']
            stock = run({'text':'G1234abcd'},kit)
            assert stock['data']['available_units']==1 and 'checkout_jwt' not in stock['data']
            payload = {'id':'i','shop':kit.name,'shop_url':kit.shop_url,'item':'G1234abcd','unit':'U001','price':6900,'currency':'credits','task':'t'}
            enc = lambda x: base64.urlsafe_b64encode(json.dumps(x,separators=(',',':')).encode()).decode().rstrip('=')
            jwt=enc({'alg':'EIP191'})+'.'+enc(payload)+'.sig'
            kit.sign_jwt = lambda payload,role: jwt
            offer=run({'text':'buy G1234abcd'},kit)
            assert offer['data']['checkout_jwt']==jwt and offer['data']['price']==6900
            repeat=run({'text':'buy G1234abcd'},kit)
            assert repeat['state']=='input_required' and 'reserved' in repeat['reply']
            h=base64.urlsafe_b64encode(hashlib.sha256(jwt.encode()).digest()).decode().rstrip('=')
            canon=g['canon']; oc={'a':1};op={'b':1}
            cm={'vct':'mandate.checkout.1','order':'O1','open_mandate':hashlib.sha256(canon(oc)).hexdigest(),'checkout_jwt':jwt,'checkout_hash':h}
            pm={'vct':'mandate.payment.1','order':'O1','open_mandate':hashlib.sha256(canon(op)).hexdigest(),'payee':kit.shop_url,'amount':6900,'currency':'credits','checkout_hash':h,'tx_hash':'0x'+'a'*64,'fee_tx_hash':'0x'+'b'*64}
            b={'order':{'id':'O1','mandates':{'checkout':{'mandate':oc},'payment':{'mandate':op}}},'checkout_jwt':jwt,'checkout_mandate':{'mandate':cm,'sig':'x'},'payment_mandate':{'mandate':pm,'sig':'y'}}
            sends=[]
            httpx.post=lambda *a,**kw:(sends.append(a[0]) or R({'settled':True}))
            bad=json.loads(json.dumps(b));bad['payment_mandate']['mandate']['amount']=6901
            assert run({'data':bad},kit)['state']=='rejected' and not sends
            good=run({'data':b},kit)
            assert good['data']['settled'] is True and len(sends)==1
            assert run({'data':b},kit)['state']=='rejected' and len(sends)==1
        finally:
            g['DB']=olddb; httpx.get=oldget; httpx.post=oldpost; kit.sign_jwt=oldsign
