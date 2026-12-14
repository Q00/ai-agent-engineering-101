def test(run, kit):
    for p in ('', 'x', '//evil.example/a', '/../a', '/a b', '/@evil.example'):
        assert run({'path': p}, kit) == {'error': 'bad path'}
    r = run({'path': '/.well-known/agent-card.json', 'n': 200}, kit)
    assert r['status'] == 200 and 0 < len(r['text']) <= 200
    r = run({'path': '/.well-known/agent-card.json', 'q': ['name']}, kit)
    assert r['matches'] and all('name' in m for m in r['matches'])
