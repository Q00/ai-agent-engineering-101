import time
def test(run, kit):
    t = time.time() + 3600 * 90
    def c(g, lp, ok=None, sku='Xsku'):
        u = [{'grade': g, 'expires_at': t}]
        x = {'shelf_hours': 100, 'list_price': lp, '_bg': ['A'], '_cok': ok or [], 'sku': sku}
        return run({'_t': {'f': '_cg', 'a': [u, x, sku]}}, kit).get('r')
    assert c('B', 5000) == 'gradeC'
    assert c('A', 5000) is None
    assert c('B', 500000) is None
    assert c('B', 5000, ['Xsku']) is None