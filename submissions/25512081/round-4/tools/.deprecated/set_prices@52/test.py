def test(run, kit):
    r = run({'median': {'G08f8a849': 12300}, 'dry': True}, kit)
    assert r['ok'] and r['dry'] and r['prices']['median']['G08f8a849'] == 12300
    return 'ok'
