import json, os

def test(run, kit):
    try:
        os.remove('test_state.json')
    except OSError:
        pass
    inv = [{'unit': 'u-t1', 'sku': 'GT1', 'cost': 1000, 'grade': 'B'}, {'unit': 'u-t2', 'sku': 'GT1', 'cost': 1200, 'grade': 'A'}]
    r = run({'customer_key': '손님A', 'sku': 'GT1', 'price': 1000, '_inventory': inv}, kit)
    assert r['ok'] is False and r['floor'] == 1546, r
    r = run({'customer_key': '손님A', 'sku': 'GT1', 'price': 3000, '_inventory': inv}, kit)
    assert r['ok'] is True and r['floor'] == 1546, r
    with open('test_state.json', encoding='utf-8') as f:
        st = json.load(f)
    assert st['offers']['손님A']['price'] == 3000 and 'reserved' not in st, st
    r = run({'customer_key': '손님A', 'sku': 'NONE', 'price': 3000, '_inventory': inv}, kit)
    assert r['ok'] is False
    return True
