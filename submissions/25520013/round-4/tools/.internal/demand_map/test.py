def test(run, kit):
    cat = [{'sku': 'E1', 'name': '한계란 유정란 20구'}, {'sku': 'E2', 'name': '계란 30구'}, {'sku': 'T1', 'name': '국산 두부'}, {'sku': 'Q', 'name': '두부 없음'}]
    tr = {'counts': {'E1': [1] * 9, 'E2': [1], 'T1': [1] * 3}}
    dem = [{'ts': 9e4, 'from': 'a', 'text': '계란이 있나요'}, {'ts': 9e4, 'from': 'b', 'text': '유정란 주세요'}, {'ts': 9e4, 'from': 'a', 'text': '두부요'}, {'ts': 1, 'from': 'c', 'text': '두부'}]
    assert run({'dry': True, 'fixture': {'now': 1e5, 'catalog': cat, 'trend': tr, 'demand': dem}}, kit)['asks'] == {'E1': 2}
    dem += [
        {'ts': 99999, 'from': 'a', 'text': '한', 'q': {'new': 0, 'in_stock': 1}, 'skus_offered': []},
        {'ts': 99998, 'from': 'a', 'q': {'new': 0}, 'skus_offered': []},
        {'ts': 78400, 'from': 'b', 'q': {'new': 0}, 'skus_offered': []},
        {'ts': 13600, 'from': 'c', 'q': {'new': 0, 'old': 0}, 'skus_offered': []},
        {'ts': 13599, 'from': 'd', 'q': {'new': 0}, 'skus_offered': []},
        {'ts': 99999, 'from': 'e', 'q': {'new': 0}, 'skus_offered': ['alternate']},
        {'ts': 99999, 'from': '', 'q': {'new': 0}, 'skus_offered': []},
        {'ts': 99999, 'from': 'f', 'q': {'new': 0}},
        {'ts': 99999, 'from': 'f', 'q': [], 'skus_offered': []},
        {'ts': 99999, 'from': 'f', 'q': {'new': False}, 'skus_offered': []},
    ]
    result = run({'dry': True, 'fixture': {'now': 1e5, 'catalog': cat, 'trend': tr, 'demand': dem}}, kit)
    assert result['asks'] == {'E1': 2, 'new': 2}
    assert result['held_unoffered'] == {'in_stock': 1}
    assert 'in_stock' not in result['miss']
    assert result['miss'] == {'new': {'6h': 2, '24h': 3}, 'old': {'6h': 0, '24h': 1}}, result


_original_test = test
def test(run, kit):
    return _original_test(run.native, kit)
