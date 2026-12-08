def test(run,kit):
    g=run.__globals__; patch=g['patch']; ns={'re':__import__('re')}
    src='def answer(args,kit,core):\n    mp,mem=core.load_mem(args)\n'
    out=patch(src); assert patch(out)==out
    exec(out,ns); fn=ns['_small_egg_pack']
    class C:
        def find_unit(self,rows,cn,s,n,now,b):
            u=rows[0];return (u['expires_at']-now,u,u['p'],u['grade']) if u['expires_at']>now and (not n or n==u['grade']) and (b is None or u['p']<=b) else None
        def _kst(self,x):return '12/08 13:13 KST'
    inv=[{'sku':'G02595b69','name':'특란 40구','grade':'B','p':18500,'expires_at':300000},{'sku':'Gab7c8b3d','name':'유정란 20구','grade':'B','p':7690,'expires_at':260000},{'sku':'G12345678','name':'볼트 10구','grade':'B','p':4000,'expires_at':400000}]
    q='40구 말고 작은 계란 있소? 세탁세제와 주방세제도 있으면 알려주시고 결제서 부탁합니다.'
    r=fn(q,inv,{},1,None,None,C());assert r['state']=='input_required' and '7,690' in r['reply'] and '세탁세제는 현재' in r['reply'] and '주방세제는 현재' in r['reply'] and 'data' not in r
    assert '재고는 현재' in fn(q,inv[:1],{},1,None,None,C())['reply']
    assert '재고는 현재' in fn(q,inv,{},1,None,7000,C())['reply']
    assert '재고는 현재' in fn('40구 말고 10구 계란',inv,{},1,None,None,C())['reply']
    assert fn('40구 특란 B등급 구매하겠습니다',inv,{},1,None,None,C()) is None
    assert '20구' in fn('40구는 많구먼. 더 작은 포장 계란 있소?',inv,{},1,None,None,C())['reply']
