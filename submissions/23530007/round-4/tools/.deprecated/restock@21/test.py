import json
def test(run, kit):
    t = json.load(open('ops/params.json', encoding='utf-8')).get('depth', {}).get('targets', {})
    ks = [k for k in t if int(t[k]) >= 4]
    assert len(ks) >= 2, t
    a, b = ks[0], ks[1]
    have = {a: int(t[a]) * 2, b: 0}
    r = run({'_t': {'f': '_aug', 'a': [[{'sku': a, 'qty': 12}, {'sku': 'Gzzzz0000', 'qty': 3}], have]}}, kit)['r']
    sk = [x.get('sku') for x in r]
    assert a not in sk and b in sk and sk.index('Gzzzz0000') > sk.index(b), r
    fq = [['Gzzzz0000', 3, 3], [a, 3, 3], [b, 3, 3]]
    o = run({'_t': {'f': '_ord', 'a': [fq, have]}}, kit)['r']
    assert [x[0] for x in o] == [b, 'Gzzzz0000'], o
    c = run({'_t': {'f': '_cap', 'a': [b, 12, {b: 1}], 'gk': {b: 1}}}, kit)['r']
    assert c == min(12, int(t[b]) - 2), c
    assert run({'_t': {'f': '_cap', 'a': [a, 3, have]}}, kit)['r'] <= 0
    assert run({'_t': {'f': '_fit', 'a': [40000, 90000, 6]}}, kit)['r'] == 2
    assert run({'_t': {'f': '_fit', 'a': [5000, 90000, 6]}}, kit)['r'] == 0
