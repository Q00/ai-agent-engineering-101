import time
def test(run, kit):
    t = time.time()
    u = [{'grade': 'A', 'expires_at': t + 3600 * 40}]
    r = run({'_t': {'f': '_cg', 'a': [u, {'shelf_hours': 100}, 'Xsku']}}, kit)
    assert 'r' in r, r
    assert r['r'] == 'gradeC', r
