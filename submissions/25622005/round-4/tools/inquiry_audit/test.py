def test(run, kit):
    r=run({'lines':10,'contains':'impossible'},kit)
    assert r['ok'] and isinstance(r['records'],list)
