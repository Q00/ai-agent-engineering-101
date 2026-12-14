def run(args,kit):
    if not kit.testing: return {'ok':False,'error':'sandbox only; live execution prohibited'}
    import importlib.util,time,datetime,httpx
    def load(name):
        spec=importlib.util.spec_from_file_location('integration_'+name,'tools/'+name+'/logic.py')
        mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod.run
    front=load('shop_front'); checkout=load('shop_checkout'); settle=load('shop_settle')
    class FakeKit:
        market='https://mock.invalid'; name='mock-shop'; shop_url='https://mock.invalid/shop'
        def token(self,role): assert role=='shop'; return 'mock-token'
        def sign_jwt(self,payload,role):
            assert role=='shop' and payload['unit']=='unit-1' and payload['item']=='SKU1' and payload['price']==500
            return 'mock-signed-jwt'
    k=FakeKit(); calls=[]; state={'inventory':[{'unit':'unit-1','sku':'SKU1','kind':'food','expires_at':datetime.datetime.fromtimestamp(time.time()+3600,datetime.timezone.utc).isoformat().replace('+00:00','Z')}], 'status':200,'response':{'settled':True}}
    class Response:
        def __init__(self,value,status=200): self.value=value; self.status_code=status
        def raise_for_status(self):
            if self.status_code>=400: raise RuntimeError('mock HTTP error')
        def json(self): return self.value
    def get(url,**kw):
        calls.append(('get',url))
        if url==k.market+'/api/catalog': return Response([{'sku':'SKU1','name':'Mock product'}])
        if url==k.market+'/api/inventory':
            assert kw['headers']['authorization']=='Bearer mock-token'
            return Response({'units':state['inventory']})
        raise AssertionError('unexpected HTTP GET')
    def post(url,**kw):
        assert url==k.market+'/api/settle' and kw['headers']['authorization']=='Bearer mock-token'
        calls.append(('post',kw['json']))
        return Response(state['response'],state['status'])
    oldget,oldpost=httpx.get,httpx.post
    try:
        httpx.get=get; httpx.post=post
        found=front({'data':{'sku':'SKU1','quantity':1}},k)
        assert found['data']['items'][0]['available_units']==1
        assert not checkout({'unit':'unit-1','sku':'SKU1','price':500},k)['ok']
        offer=checkout({'authorization':'approved','unit':'unit-1','sku':'SKU1','price':500},k)
        assert offer['ok'] and offer['checkout_jwt']=='mock-signed-jwt'
        body={'order':{'id':'mock-order'},'checkout_jwt':offer['checkout_jwt'],'checkout_mandate':{'mandate':{},'sig':'mock'},'payment_mandate':{'mandate':{},'sig':'mock'}}
        before=len(calls); assert not settle({'body':body},k)['ok'] and len(calls)==before
        assert settle({'authorization':'approved','body':body},k)['ok'] and calls[-1][1]==body
        state['status']=503; state['response']={'error':'unavailable'}
        assert settle({'authorization':'approved','body':body},k)['status']==503
        state['status']=200; state['response']={'settled':False}
        assert not settle({'authorization':'approved','body':body},k)['ok']
        state['inventory']=[]
        absent=front({'data':{'sku':'SKU1','quantity':1}},k)
        assert absent['data']['items'][0]['available_units']==0
        assert not checkout({'authorization':'approved','unit':'unit-1','sku':'SKU1','price':500},k)['ok']
        def offline(*a,**kw): raise RuntimeError('mock offline')
        httpx.get=offline
        assert 'data' not in front({'data':{'sku':'SKU1','quantity':1}},k)
        assert not checkout({'authorization':'approved','unit':'unit-1','sku':'SKU1','price':500},k)['ok']
        return {'ok':True,'scope':'mocked integration; not live A2A or real settlement','checks':['ISO expiry owned stock','authorization','checkout handoff','settlement response','503','unconfirmed settlement','stock disappearance','network failure']}
    finally:
        httpx.get=oldget; httpx.post=oldpost
