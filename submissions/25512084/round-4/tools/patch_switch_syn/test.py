def test(run, kit):
    import os
    p = 'data/_syn_test.py'
    open(p, 'w', encoding='utf-8').write("KEYS=['계란']\n\ndef _kw(text):\n    t=str(text or '')\n    return set(k for k in KEYS if k in t)\n\ndef other():\n    return 1\n")
    r = run({'mode': 'dry_run', 'path': p}, kit)
    assert r['ok'] and r['changed'], r
    r2 = run({'mode': 'apply', 'path': p}, kit)
    assert r2['ok'], r2
    src = open(p, encoding='utf-8').read()
    assert 'SYN=' in src and 'def other' in src
    ns = {}
    exec(compile(src, p, 'exec'), ns)
    kw = ns['_kw']
    assert kw('계란 40구 있어요? 살게요') & kw('Fresh 한끼해줘 1+등급란 40구 특란')
    assert kw('쌀 5kg 살게요') & kw('독도사랑 새청무 쌀 5kg')
    assert not (kw('콩나물 주세요') & kw('[반찬천국] 취나물'))
    r3 = run({'mode': 'apply', 'path': p}, kit)
    assert r3['ok'] and r3.get('changed') is False
