def test(run,kit):
    r=run({'mode':'selftest'},kit)
    assert r['ok'] and r['tests']==8 and not r['applied']