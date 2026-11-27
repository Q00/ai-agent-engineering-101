import json
def test(run, kit):
    t = json.load(open('ops/params.json', encoding='utf-8')).get('depth', {}).get('targets', {})
    ks = [k for k in t if int(t[k]) >= 4 and k not in ('G159be1f8', 'G045659e8', 'G0d8316fb')]
    assert len(ks) >= 2, t
    a, b = ks[0], ks[1]
    have = {a: int(t[a]) * 2, b: 0}
    r = run({'_t': {'f': '_aug', 'a': [[{'sku': a, 'qty': 12}, {'sku': 'Gzzzz0000', 'qty': 3}, {'sku': 'G159be1f8', 'qty': 9}], have]}}, kit)['r']
    sk = [x.get('sku') for x in r]
    assert a not in sk and b in sk and 'G159be1f8' not in sk and sk.index('Gzzzz0000') > sk.index(b), r
    fq = [['G159be1f8', 9, 3], ['Gzzzz0000', 3, 3], [a, 3, 3], ['G0d8316fb', 3, 3], [b, 3, 3]]
    o = run({'_t': {'f': '_ord', 'a': [fq, have]}}, kit)['r']
    assert [x[0] for x in o] == [b, 'Gzzzz0000'], o
    assert run({'_t': {'f': '_cap', 'a': ['G045659e8', 3, {}]}}, kit)['r'] == 0
    c = run({'_t': {'f': '_cap', 'a': [b, 12, {b: 1}], 'gk': {b: 1}}}, kit)['r']
    assert c == min(12, int(t[b]) - 2), c
    assert run({'_t': {'f': '_cap', 'a': [a, 3, have]}}, kit)['r'] <= 0
    assert run({'_t': {'f': '_fit', 'a': [40000, 90000, 6]}}, kit)['r'] == 2
    assert run({'_t': {'f': '_fit', 'a': [5000, 90000, 6]}}, kit)['r'] == 0
