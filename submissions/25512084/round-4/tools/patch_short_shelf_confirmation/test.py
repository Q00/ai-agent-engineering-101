def test(run,kit):
    import re
    from types import SimpleNamespace
    g=run.__globals__
    block='    # PROMO_SHORT_V2\n    _promo_price=re.search(r"([\\d,]+)\\s*(?:크레딧|원)",q)\n'+g['OLD']+'''\n        _sku=str(got[1].get('sku','')).lower()
        _matches=[]
        for _unit in inv:
            _choice=core.find_unit([_unit],cn,_sku,grade,now,budget)
            '''+g['OF']+'''\n                _matches.append(_choice)
        if not _matches:
            return None
        got=min(_matches,key=lambda x:x[0])
    return got
'''
    src='def f(q,got,inv,core,cn=None,grade="C",now=0,budget=None):\n'+block
    new=g['patch'](src)
    assert g['patch'](new)==new
    ns={'re':re};exec(new,ns)
    near=(500,{'sku':'Xa','grade':'C'},4030); far=(999999,near[1],4030)
    other=(5,{'sku':'Y','grade':'C'},4030)
    wrong=(8,{'sku':'Xa','grade':'B'},4030)
    core=SimpleNamespace(find_unit=lambda a,c,s,d,n,b:a[0] if a[0][1]['sku'].lower()==s and a[0][1]['grade']==d else None)
    f=ns['f']; inv=[far,other,wrong,near]
    assert f('공지 임박 현재 가격',far,inv,core)==near
    assert f('공지 임박 4,030크레딧',far,inv,core)==near
    assert f('공지 임박 4,200크레딧',far,inv,core) is None
    assert f('공지 임박 가격',far,[far],core) is None
    assert f('일반 가격',far,inv,core)==far
    return {'ok':True}