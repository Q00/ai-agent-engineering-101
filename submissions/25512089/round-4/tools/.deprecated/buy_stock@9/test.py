def test(run,kit):
    # No live HTTP, wallet, or files. The external audit also exercises real temp-file exclusivity.
    import io,json,time,copy,httpx
    now=int(time.time()); sku='G08f8a849'; addr='0x'+'1'*40; tx='0x'+'a'*64; data='0x'+'b'*64
    args=dict(sku=sku,grade='B',qty=1,max_cost=11714,target_price=13228,quote_only=False)
    ap=dict(args,approved=True,expires_at=now+600)
    chain=dict(network='maroo-testnet',chain_id=450815,market_fee_bps=100,network_fee_credits=420,credit_wei=10**15,market_address=addr)
    inv=dict(balance=4984925,units=[])
    unit=dict(unit='mock-unit',sku=sku,grade='B',kind='food',cost=9992,expires_at=now+15*86400)
    quote=dict(quote='mock-q',total=9992,goods=9992,storage=0,forum_fees=0,expires_in=120,units=[unit],pay=dict(to=addr,wei=str(9992*10**15),data=data))
    class R:
        status_code=200
        def __init__(self,obj,status=200): self.obj=obj; self.status_code=status
        def json(self): return copy.deepcopy(self.obj)
        def raise_for_status(self):
            if self.status_code>=400: raise ValueError('mock HTTP error')
    class F:
        def __init__(self): self.present=False
        def exists(self): return self.present
        def open(self,mode,**kw):
            assert mode=='x'
            if self.present: raise FileExistsError('duplicate')
            self.present=True; return io.StringIO()
        def write_text(self,*a,**kw): assert self.present
    marker=F(); calls=[]
    class A:
        def read_text(self,**kw): return json.dumps(ap)
    class K:
        market='https://mock.invalid'
        def token(self,role): return 'mock'
        def pay(self,to,wei,data,role):
            assert marker.present and (to,wei,data,role)==(addr,9992*10**15,'0x'+'b'*64,'shop')
            calls.append(1); return tx
    def get(url,**kw):
        if url.endswith('/api/chain'): return R(chain)
        if url.endswith('/api/inventory'): return R(inv)
        if url.endswith('/api/restock'): return R(dict(open=True,now=now,closes_at=now+150))
        raise AssertionError('unexpected GET')
    def post(url,**kw):
        assert url.endswith('/api/supply')
        if kw['json']==dict(sku=sku,qty=1): return R(quote,402)
        assert kw['json']==dict(quote='mock-q',tx_hash=tx)
        return R(dict(total=9992,units=[unit]))
    g=run.__globals__
    old_attempt,old_approval=g['ATTEMPT'],g['APPROVAL']
    old_get,old_post=httpx.get,httpx.post
    try:
        g['ATTEMPT'],g['APPROVAL']=marker,A()
        httpx.get,httpx.post=get,post
        k=K(); r=run(dict(args,quote_only=True),k); assert r['eligible_estimate'] and r['net_estimate']==2894 and not calls,r
        inv['units']=[dict(sku='other',cost=45000)]; assert not run(args,k)['bought'] and not calls; inv['units']=[]
        quote['pay']['to']='0x'+'2'*40; assert not run(args,k)['bought'] and not calls; quote['pay']['to']=addr
        quote['pay']['wei']='1'; assert not run(args,k)['bought'] and not calls; quote['pay']['wei']=str(9992*10**15)
        inv['balance']=1; assert not run(args,k)['bought'] and not calls; inv['balance']=4984925
        quote['expires_in']=10; assert not run(args,k)['bought'] and not calls; quote['expires_in']=120
        r=run(args,k); assert r['bought'] and len(calls)==1,r
        assert not run(args,k)['bought'] and len(calls)==1
    finally:
        g['ATTEMPT'],g['APPROVAL']=old_attempt,old_approval
        httpx.get,httpx.post=old_get,old_post
