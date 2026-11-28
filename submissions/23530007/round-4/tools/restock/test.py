import time
def test(run, kit):
    t = time.time()
    u = [{'grade': 'A', 'expires_at': t + 3600 * 10}]
    r = run({'_t': {'f': '_cg', 'a': [u, {'shelf_hours': 100}, 'Xsku']}}, kit)
    assert r.get('r') == 'gradeC', r
    u = [{'grade': 'C', 'expires_at': t + 3600 * 60}]
    r = run({'_t': {'f': '_cg', 'a': [u, {'shelf_hours': 100}, 'Xsku']}}, kit)
    assert r.get('r') is None, r
    u = [{'grade': 'C'}]
    r = run({'_t': {'f': '_cg', 'a': [u, {}, 'Xsku']}}, kit)
    assert r.get('r') == 'gradeC', r
