import json
def test(run, kit):
    t = json.load(open('ops/params.json', encoding='utf-8')).get('depth', {}).get('targets', {})
    ks = [k for k in t if int(t[k]) >= 4 and k not in ('G159be1f8', 'G045659e8', 'G0d8316fb')]
    assert len(ks) >= 2, t
    a, b = ks[0], ks[1]
    have = {a: int(t[a]) * 2, b: 0}
    assert run({'_t': {'f': '_cg', 'a': [[{'grade': 'A'}, {'grade': 'C'}]]}}, kit)['r'] == 'gradeC'
    assert run({'_t': {'f': '_cg', 'a': [[{'grade': 'A'}, {'grade': 'B'}]]}}, kit)['r'] is None
    assert 'G159be1f8' not in run({'_t': {'f': '_nb', 'a': []}}, kit)['r'] or 'G159be1f8' in str(json.load(open('ops/params.json')).get('depth', {}).get('no_buy'))
    ct = int(t.get('G159be1f8', 0) or 0)
    assert run({'_t': {'f': '_cap', 'a': ['G159be1f8', 50, {'G159be1f8': 0}]}}, kit)['r'] == min(50, ct)
    r = run({'_t': {'f': '_aug', 'a': [[{'sku': a, 'qty': 12}, {'sku': 'Gzzzz0000', 'qty': 3}], have]}}, kit)['r']
    sk = [x.get('sku') for x in r]
    assert a not in sk and b in sk and sk.index('Gzzzz0000') > sk.index(b), r
    o = run({'_t': {'f': '_ord', 'a': [[['Gzzzz0000', 3, 3], [a, 3, 3], ['G0d8316fb', 3, 3], [b, 3, 3]], have]}}, kit)['r']
    assert [x[0] for x in o] == [b, 'Gzzzz0000'], o
    assert run({'_t': {'f': '_cap', 'a': ['G045659e8', 3, {}]}}, kit)['r'] == 0
    assert run({'_t': {'f': '_fit', 'a': [40000, 90000, 6]}}, kit)['r'] == 2
