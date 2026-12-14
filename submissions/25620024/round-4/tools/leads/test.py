def test(run, kit):
    g = run.__globals__
    g['TESTING'][0] = True
    try: r = g['leads_op']({'op': 'leads'}, kit, [], 0)
    finally: g['TESTING'][0] = False
    assert r['leads'] == [] and 'how' in r                                        # an empty shelf answers nobody
