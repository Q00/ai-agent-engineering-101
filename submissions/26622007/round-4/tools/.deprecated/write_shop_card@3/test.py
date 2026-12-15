def test(run, kit):
    import json, os
    inv = {'units': [{'sku': 'EGG', 'name': '[한] 계란 20구', 'grade': 'C', 'cost': 6000},
                     {'sku': 'EGG', 'name': '[한] 계란 20구', 'grade': 'B', 'cost': 6300}]}
    try:
        out = run({'_inventory': inv}, kit)
        card = json.load(open('card.test.json', encoding='utf-8'))
        assert out['written'] and card['name'] == '노차네 구멍가게'
        assert 'Furniture' not in json.dumps(card, ensure_ascii=False) and '가구점' not in card['description']
        out = run({'_inventory': inv, 'stock': {'EGG': {'C': 7200, 'B': 10100}}}, kit)
        card = json.load(open('card.test.json', encoding='utf-8'))
        assert out['written'] and card['description'].endswith('지금 재고(등급별 가격): 계란 20구 C 7,200·B 10,100크레딧'), card
        assert not run({'_inventory': inv, 'stock': {'EGG': {'C': 5000}}}, kit)['written']     # under the floor
        assert not run({'_inventory': inv, 'stock': {'EGG': {'A': 12000}}}, kit)['written']    # no A in stock
        assert not run({'_inventory': inv, 'stock': {'RICE': {'B': 60000}}}, kit)['written']   # not held
        assert not run({'_inventory': inv, 'stock': '계란 C 100'}, kit)['written']             # free text refused
    finally:
        if os.path.exists('card.test.json'):
            os.remove('card.test.json')
    return 'ok'
