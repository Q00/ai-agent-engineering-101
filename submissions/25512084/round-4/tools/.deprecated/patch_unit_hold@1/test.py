def test(run,kit):
    import os
    d='data/holdtest'
    os.makedirs(d,exist_ok=True)
    core=os.path.join(d,'merchant_core.py')
    open(core,'w',encoding='utf8').write('def answer(args,kit):\n    return {"reply":"x","data":{"a":1}}\n')
    try:
        r=run({'mode':'dry_run','path':core},kit)
        assert r['ok'] and r['selftest']=='ok',r
        assert r.get('dry_run') and not r['applied']
        r2=run({'mode':'apply','path':core},kit)
        assert r2['applied'] and r2['ok'],r2
        src=open(core,encoding='utf8').read()
        assert 'UNIT HOLD v100' in src
        r3=run({'mode':'apply','path':core},kit)
        assert r3.get('already'),r3
    finally:
        for p in (core,core+'.bak_hold',os.path.join(d,'unit_holds.json')):
            try:os.remove(p)
            except OSError:pass
        try:os.rmdir(d)
        except OSError:pass
    return True
