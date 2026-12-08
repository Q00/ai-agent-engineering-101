import os

def test(run,kit):
    fp='data/_holdttl_test_mod.py'
    os.makedirs('data',exist_ok=True)
    with open(fp,'w',encoding='utf8') as f:
        f.write('X=1\nHOLD_TTL=900\nprint(X)\n')
    try:
        r=run({'ttl':120,'mode':'apply','path':fp},kit)
        assert r.get('ok'), r
        assert r.get('applied'), r
        with open(fp,encoding='utf8') as f:s=f.read()
        assert 'HOLD_TTL=120' in s, s
        r2=run({'ttl':120,'mode':'apply','path':fp},kit)
        assert r2.get('ok') and not r2.get('applied'), r2
        r3=run({'ttl':60,'mode':'dry_run','path':fp},kit)
        assert r3.get('ok') and r3.get('dry_run'), r3
    finally:
        for p in [fp, fp+'.bak_ttl', fp+'.tmp']:
            if os.path.isfile(p):
                try:os.remove(p)
                except OSError:pass
    return True
