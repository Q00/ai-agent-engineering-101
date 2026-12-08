def test(run,kit):
    import textwrap
    g=run.__globals__
    old=g['OLD'];new=g['NEW'];patch=g['patch']
    src='def f():\n'+old
    assert patch(src)=='def f():\n'+new and patch(patch(src))==patch(src)
    from types import SimpleNamespace
    saved=[]
    def find(inv,cn,s,grade,now,budget,longest=False):
        assert s=='sku' and budget==2000
        for u in inv:
            if u['sku']==s and (not grade or grade==u['grade']) and u['price']<=budget:return (10,u,u['price'],u['grade'])
    c=SimpleNamespace(filter_held=lambda inv,task:[x for x in inv if x['unit']!='otherhold'],find_unit=find,_kst=lambda x:'12/5 09:00 KST',save_mem=lambda *a,**kw:saved.append(kw))
    ns={};exec('def f(core, inv, u, grade):\n    jwt=None;task="t";cn={};s="sku";now=100;budget=2000;_lq7=False;mp=None\n'+new,ns)
    orig={'unit':'held','sku':'sku','grade':'A','price':1900}
    inv=[orig,dict(orig,unit='otherhold'),dict(orig,unit='cheap',grade='C',price=1500,expires_at=200)]
    r=ns['f'](c,inv,orig,'A');assert '잠시 후' in r['reply'] and not saved
    r=ns['f'](c,inv,orig,None);assert r['state']=='input_required' and 'data' not in r and '1,500' in r['reply'] and saved[-1]['unit']=='cheap'
    assert run({'mode':'apply'},kit)['isolated']
