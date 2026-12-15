def test(run, kit):
    n = 1e6; H = 3600
    hist = {'A': [[n - 30 * H, 1, 'R'], [n - 20 * H, 0, 'R'], [n - 10 * H, 1, 'R'], [n - 5 * H, 1, 'E']], 'B': [[n - 9 * H, 0, 'R'], [n - H, 0, 'R']],
            'C': [[n - 40 * H + i * H, i < 6, 'X'] for i in range(16)]}
    q = lambda t, x: {'ts': n - t, 'from': 'A', 'skus_offered': [1], 'text': x}
    fx = {'now': n, 'hist': hist, 'demand': [{'ts': n - H, 'from': 'A', 'skus_offered': []}, {'ts': n - H, 'from': 'B', 'skus_offered': []}, q(31 * H, '쌀'), q(11 * H, '쌀'), q(H, '쌀 5kg'), q(150, '쌀'), q(9, '쌀 2kg')],
          'catalog': [{'sku': 'R', 'name': '새청무 쌀 5kg'}], 'book': [{'ts': n - 99, 'bought': [{'sku': 'R', 'supplied_at': n - 200}]}],
          'promises': [{'ts': n - H, 'buyer': 'A', 'text': '삼겹살 들어오면 알려줘요'}, {'ts': n - H, 'buyer': 'N', 'text': '두부 있나요'}], 'stock': [{'sku': 'R'}, {'sku': 'P', 'name': '[도드람] 생 삼겹살 500g'}, {'sku': 'Q', 'name': '국산 두부'}],
          'state': {'pred': [[n - 7 * H, 'A', 'E'], [n - 7 * H, 'C', 'X'], [n - H, 'A', 'R']]}}
    r = run({'dry': True, 'fixture': fx}, kit); b = r['buyers']
    assert 'B' not in b and b['N']['pitch'] == ['Q'] and b['A']['pitch'] == ['P', 'R'] and b['A']['unmet'] == 1 and b['A']['top'][0] == 'R' and not b['A']['churn'] and b['C']['churn']
    assert r['sku']['R'] == {'n': 1, 'ours': 0.6} and 'E' not in r['sku'] and r['hit'] == {'checked': 2, 'mkt': 1, 'ours': 1} and r['wallet'] == {'prev6h': 1.0, 'last6h': 1.0}
    assert r['demand'] == {'R': {'exp6h': .5, 'asks': 3, 'out': 1}, 'E': {'exp6h': .5, 'asks': 0, 'out': 0}}

_original_test = test
def test(run, kit):
    return _original_test(run.native, kit)
