import json

def test(run, kit):
    now = 1796000000
    rice = lambda **o: dict({'sku': 'R', 'kind': 'food', 'name': '독도사랑 새청무 쌀 5kg / 26년산 햅쌀', 'grade': 'B', 'cost': 10000, 'expires_at': now + 700 * 3600}, **o)
    egg = {'sku': 'E', 'kind': 'food', 'name': '[한계란] 난각번호 1번 계란 20구', 'grade': 'A', 'cost': 6000, 'expires_at': now + 3 * 3600}
    old = {'sku': 'X', 'kind': 'food', 'name': '지난 두부', 'grade': 'C', 'cost': 2000, 'expires_at': now - 10}
    curtain = {'sku': 'G000f6cda', 'kind': 'goods', 'name': '지나송 마리엔 웨딩스타일 이중암막커튼', 'cost': 80000, 'list_price': 136900}
    args = {'units': [rice(), rice(), rice(grade='C', cost=9000), egg, old, curtain], 'plan': [{'sku': 'E'}, {'sku': 'R'}], 'grade_prices': {'R': {'B': 12000, 'C': 9600}}, 'sales': {'E': 7000}, 'tuning': {'price_factor': 0.95}, 'now': now}
    x = run(args, kit)
    d = x['description']
    assert x['name'] == kit.name and 'skills' in x and 'http' not in x['skills'][0], x
    g = run.__globals__
    assert g['price'](rice(), args['grade_prices'], {}, {'price_factor': 0.95}, now) == 11400
    assert g['price'](rice(grade='C', cost=9000), args['grade_prices'], {}, {'price_factor': 0.95}, now) == 9758
    assert g['price'](egg, {}, {'E': 7000}, {}, now) == 6273
    assert g['price'](rice(), {}, {}, {'price_factor': 0.5}, now) == 10819
    assert '한계란' not in d and '난각번호 1번 계란 20구 A등급 6,273원' in d, d
    assert '독도사랑 새청무 쌀 5kg C등급 9,758원(3개)' in d, d
    assert d.index('난각번호') < d.index('독도사랑'), d
    assert '지난 두부' not in d and '지나송 암막커튼 540x230cm 136,900원(G000f6cda)' in d, d
    sk = {s['id']: s for s in x['skills']}
    assert '독도사랑 새청무 쌀 5kg C등급 9,758원 (3개)' in sk['inquiry']['description'], x
    assert [s['id'] for s in x['skills']] == ['buy', 'inquiry', 'alternatives', 'questions', 'offer', 'loyal', 'private', 'care'], x['skills']
    assert all(s['name'] and s['description'] and isinstance(s['tags'], list) and isinstance(s['examples'], list) for s in x['skills']), x['skills']
    allx = json.dumps([s for s in x['skills'] if s['id'] != 'loyal'], ensure_ascii=False)
    assert '3%' in sk['loyal']['description'] and '원장' in sk['loyal']['description'] and '단골 손님은 3% 할인' in d, (sk['loyal'], d)
    assert '봉인' in sk['private']['description'] and '주인' in sk['care']['description'] and '할인' not in allx and '배송' not in allx, allx
    assert '봉인됩니다' in d, d
    y = run({'units': [curtain], 'now': now}, kit)
    assert '채우는 중' in y['description'], y
    assert g['short']('(냉장) 다담 된장/청국장') == '다담 된장' and g['short']('[반찬천국] 취나물') == '취나물'
    mat = {'sku': 'G0667d440', 'kind': 'goods', 'name': '지누스 그린티 에어 하이브리드 스프링 매트리스 20cm', 'cost': 210000, 'list_price': 347850}
    fm = g['build']([mat, curtain, {'sku': 'Gf', 'kind': 'food', 'name': '쌀', 'grade': 'B', 'cost': 1000, 'list_price': 3000, 'expires_at': 10 ** 10}], [], {}, {}, {}, 'kcwarni-mart', 'https://x.example', 1)['description']
    assert '지누스 스프링 매트리스 20cm 295,000원(G0667d440), 지나송 암막커튼 540x230cm 136,900원(G000f6cda)' in fm, fm
    return [d[:120], len(d)]
