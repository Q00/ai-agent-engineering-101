def test(run,kit):
    import time,re,tempfile
    from pathlib import Path
    from types import SimpleNamespace
    from concurrent.futures import ThreadPoolExecutor
    g=run.__globals__
    src="def fixture():\n    task=args.get('task_id')\n    if not (BUY.search(q) and not COND.search(q)):\n        pass\n    jwt,claim=m.checkout(kit,u,p,task,now)\n    x='그대로 결제하시면 됩니다.'\n"
    out=g['patch'](src);compile(out,'fixture','exec');assert g['patch'](out)==out
    ns={'re':re,'time':time,'REFUSE':re.compile('가격만')};exec(g['HELPER'],ns)
    b=ns['_explicit_buy'];assert b('구매하겠습니다') and b('서명 결제서 부탁드립니다') and not b('가격 알려주세요') and not b('가격만 알려주세요. 구매하겠습니다.')
    Path('data').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir='data') as d:
        p=Path(d)/'holds.json';core=SimpleNamespace(_hp=lambda:str(p));calls=[]
        def sign(x,role):
            assert role=='shop';calls.append(x);return 'x.y.z'
        k=SimpleNamespace(name='shop',shop_url='https://shop.test',sign_jwt=sign)
        u=dict(unit='u1',sku='G12345678',grade='C',expires_at=time.time()+3600,cert='cert')
        f=ns['_signed_switch']
        with ThreadPoolExecutor(2) as ex:
            results=list(ex.map(lambda t:f(k,u,4200,t,time.time(),core),['a','b']))
        assert results.count(('x.y.z','C'))==1 and len(calls)==1,results
        t=calls[0]['task'];assert f(k,u,4200,t,time.time(),core)==('x.y.z','C') and len(calls)==1
        assert calls[0]['cert']=='cert' and calls[0]['price']==4200
        assert f(k,dict(u,expires_at=1),4200,'new',time.time(),core)==(None,None)
        assert f(k,dict(u,unit='u2'),100,'new',time.time(),core)==(None,None)
    return {'ok':True}
