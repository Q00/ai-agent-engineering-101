import time
def test(run, kit):
    now = time.time()
    def cg(gs, x, s='Gx'):
        qu = [{'grade': g} for g in gs]
        return run({'_t': {'f': '_cg', 'a': [qu, x, s]}}, kit)['r']
    food = {'kind': 'food', 'shelf_hours': 96}
    assert cg(['B', 'C', 'B', 'B'], food) == 'gradeC'
    assert cg(['B', 'C'], {'kind': 'food', 'shelf_hours': 720}, 'G0746760c') == 'gradeC'
    assert cg(['A', 'C'], {'kind': 'goods'}) == 'gradeC'
    assert cg(['A', 'C'], {}) == 'gradeC'
    assert cg(['A', 'B', 'B', 'A'], food) is None
    # old rule gone: eggs with 2 zero windows still refuse C
    assert cg(['B', 'C', 'B', 'B'], food, 'Gab7c8b3d') == 'gradeC'
    # life share < 0.45 is C even if quote says B
    qu = [{'grade': 'B', 'expires_at': now + 0.3 * 96 * 3600}]
    assert run({'_t': {'f': '_cg', 'a': [qu, food, 'Gx']}}, kit)['r'] == 'gradeC'
    qu = [{'grade': 'A', 'expires_at': now + 0.9 * 96 * 3600}]
    assert run({'_t': {'f': '_cg', 'a': [qu, food, 'Gx']}}, kit)['r'] is None
    # re-quote with 2 units, max 2 per SKU, for every lot type
    assert run({'_src': ["bad = _cg(qu, x, s) or bad", "_RQ.get(s, 0) < 2", "todo.insert(i, [s, 2,", '_OLD = set()']}, kit)['r']
