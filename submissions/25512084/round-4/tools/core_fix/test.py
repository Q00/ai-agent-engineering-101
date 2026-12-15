def test(run, kit):
    import os
    p = 'data/_t_core_fix.py'
    os.makedirs('data', exist_ok=True)
    with open(p, 'w', encoding='utf8') as f:
        f.write('def f():\n    return 1,2\n,\n')
    r = run({'path': p}, kit)
    assert r['ok'] is True, r
    assert r['written'] is True, r
    with open(p, encoding='utf8') as f:
        s = f.read()
    assert '\n,\n' not in s, s
    os.remove(p)
