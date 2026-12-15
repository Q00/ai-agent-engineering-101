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
        # 11/25 08:25: 13 SKUs were cut at 240 characters in the middle of the 7th ("... 계란 무항생제 크레딧", no price) and
        # the other 6 were not on the card. Every item shown is whole; what does not fit is counted, not cut.
        many = {'units': [{'sku': 'G%08x' % i, 'name': '아주 긴 이름의 먹을거리 %02d번 500g 상온보관' % i, 'grade': 'B', 'cost': 3000} for i in range(40)]}
        out = run({'_inventory': many, 'stock': {'G%08x' % i: {'B': 5000 + i} for i in range(13)}}, kit)
        line = json.load(open('card.test.json', encoding='utf-8'))['description'].split('지금 재고(등급별 가격): ')[1]
        assert out['written'] and out['shown'] == 13 and out['left_out'] == 0, out
        assert all(('B 5,%03d' % i) in line for i in range(13)) and line.endswith('B 5,012크레딧'), line
        out = run({'_inventory': many, 'stock': {'G%08x' % i: {'B': 5000 + i} for i in range(40)}}, kit)
        line = json.load(open('card.test.json', encoding='utf-8'))['description'].split('지금 재고(등급별 가격): ')[1]
        assert out['written'] and out['shown'] + out['left_out'] == 40 and out['left_out'] > 0, out
        assert line.endswith('크레딧 외 %d종(문의 주세요)' % out['left_out']) and len(line) < 760, line
        wide = run({'_inventory': many, 'stock': {'G00000000': {('B' + ' ' * i): 5000 for i in range(120)}}}, kit)
        assert not wide['written'] and '깁니다' in wide['error'], wide                           # one item too long for the line: no empty stock line
        assert all(part.strip().split(' ')[-1].replace(',', '').replace('크레딧', '').isdigit()
                   for part in line.split('크레딧')[0].split(' / ')), line                     # every item ends with its price
    finally:
        if os.path.exists('card.test.json'):
            os.remove('card.test.json')
    return 'ok'
