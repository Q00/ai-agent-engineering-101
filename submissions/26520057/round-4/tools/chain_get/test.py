def test(run, kit):
    for t in ('0x12', 'abc', '0x' + 'g' * 64):
        assert run({'tx': t}, kit) == {'error': 'bad tx'}
    for p in ('', 'x', '//evil.example/a', '/../a', '/a b', '/@evil.example'):
        assert run({'path': p}, kit) == {'error': 'bad path'}
    r = run({'tx': '0xa904437292a759f1f07ff1e83271a2b932b001bb7c1f2e0153486dc70bfbdb3f'}, kit)
    assert r['from'] and r['to'] and int(r['wei']) >= 0 and r['credits'] == int(r['wei']) / 10 ** 15
