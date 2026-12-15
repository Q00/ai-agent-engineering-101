def test(run,kit):
    import ast,time
    from pathlib import Path
    from types import SimpleNamespace as NS
    p=Path('data/merchant_switch.py');n=run.__globals__['patch'](p.read_text());ns={};exec(compile(n,str(p),'exec'),ns)
    f=ns['_signed_switch'];calls=[]
    def sign(p,r):calls.append(p);return 'orig.fixture.sig'
    fake=NS(name='fixture',shop_url='https://fixture.invalid',sign_jwt=sign);now=time.time()
    u=dict(unit='fixture',sku='G159be1f8',grade='C',expires_at=now+3600)
    q='죄송하지만 결제할 때 서명 검증이 안 된다고 나와서 결제가 안 됐어요. 결제서 원문을 새로 발급해 주실 수 있나요? 취나물 C등급 1,850원 그 상품입니다.'
    ex=next(x.value for x in ast.walk(ast.parse(n)) if isinstance(x,ast.Assign) and any(isinstance(y,ast.Name) and y.id=='recovery' for y in x.targets));assert eval(compile(ast.Expression(ex),'<fixture>','eval'),dict(re=ns['re'],q=q))
    h=Path('data/recovery_check.json');c=NS(_hp=lambda:str(h));h.write_text('{}')
    try:
        assert f(fake,u,1850,'owner',now,c,recovery=True)==(None,None) and not calls
        original=f(fake,u,1850,'owner',now,c);assert original==('orig.fixture.sig','C')
        before=h.read_text();assert f(fake,u,1850,'owner',now,c,recovery=True)==original
        assert f(fake,u,1850,'different',now,c,recovery=True)==(None,None)
        assert f(fake,u,1900,'owner',now,c,recovery=True)==(None,None)
        assert f(fake,u,1850,'different',now,c)==(None,None)
        assert h.read_text()==before and len(calls)==1
    finally:
        for x in (h,h.with_suffix('.lock'),h.with_suffix('.switch.tmp')):x.unlink(missing_ok=True)
    assert run({'mode':'dry_run'},kit)['ok']