def test(run, kit):
    g = run.__globals__
    g['TESTING'][0] = True
    try: assert g['visit']({'ts': 1, 'from': 'test'}) is None                    # a test leaves no record that looks like a customer
    finally: g['TESTING'][0] = False
    assert run({}, kit)['ok']
