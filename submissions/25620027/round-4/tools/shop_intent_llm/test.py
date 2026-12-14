import json, time
from pathlib import Path
from logic import gate, validate, adjust_scope, adjust_denied, interpretation, size_conflict, negated, conditional_ready


def test(run, kit):
    assert run({}, kit)['mode'].startswith('LLM reads ambiguous')
    refused = {'allowed': {}, 'info': (), 'refused': (('kimchi', '김치'),), 'hold': True, 'precise': False}
    held = {'allowed': {}, 'info': (('tofu', '두부'),), 'refused': (), 'hold': True, 'precise': True}
    issued = {'allowed': {('tofu', '두부'): '두부'}, 'info': (), 'refused': (), 'hold': False, 'precise': True}
    assert 'negation' in gate('총각김치 말고 다른 김치도 있나요', refused)
    assert gate('총각김치 말고 다른 김치도 있나요', issued) == []
    assert 'conditional' in gate('두부 있으면 조건 괜찮은 상품은 결제서 부탁해요', held)
    assert gate('두부 조건 괜찮으면 결제서. 확인 후 다시 요청하겠습니다', held) == []
    cands = [{'id': 'G00000001', 'name': '총각김치 2kg'}, {'id': 'G00000003', 'name': '국산콩 연두부 300g'}]
    raw = json.dumps({'want': [{'item': '김치', 'catalog_id': 'G99999999', 'grade': None, 'size': None, 'life': 48,
                                'qty': None}], 'exclude': [{'item': '총각김치', 'catalog_id': 'G00000001'}],
                      'checkout_wanted': True, 'named_price': 7000, 'confidence': 0.9})
    got = validate(raw, '총각김치 말고 다른 김치 6,550원이면 결제서', cands)
    assert got['want'][0]['catalog_id'] is None and got['out_of_list'] == 1
    assert got['want'][0]['life'] is None and got['named_price'] is None
    assert validate('not json', 'x', cands) is None
    subjects = lambda item: tuple(t for t in (('kimchi', '김치'), ('tofu', '두부')) if t[1] in item)
    after = adjust_scope('총각김치 말고 다른 김치도. 확인하고 결정하겠습니다.', {**refused, 'refused': (('kimchi', '김치'), ('kimchi', '총각김치'))},
                         got, subjects)
    assert after['refused'] == (('kimchi', '총각김치'),) and after['hold'] is True
    released = adjust_scope('두부 조건 괜찮은 상품은 결제서 부탁해요', held,
                            {**got, 'want': [{'item': '두부', 'catalog_id': None, 'checkout': True}], 'exclude': []}, subjects)
    # v3h: LLM checkout:true 해제도 재고로 조건을 검증해야 한다. 시험 상자에는 재고 스냅샷이 없으므로 풀리지 않는다(fail-closed).
    assert released['hold'] is True and not released['allowed']
    stock = [{'sku': 'G00000003', 'name': '국산콩 연두부 300g'}, {'sku': 'G00000004', 'name': '실큰두부'},
             {'sku': 'G00000005', 'name': '취나물'}]
    interp = {'want': [{'item': '연두부', 'catalog_id': 'G00000003'}], 'exclude': [], 'confidence': 0.9}
    assert adjust_denied({'G00000003', 'G00000004'}, stock, interp) == {'G00000004'}
    assert adjust_denied({'G00000003', 'G00000004'}, stock, {**interp, 'confidence': 0.5}) == {'G00000003', 'G00000004'}
    assert interpretation('총각김치 말고 김치', refused, call=lambda body: 1 / 0) is None   # 표식 없음 → 호출 안 함
    # v2: 손님 원문이 이긴다 — 원문 크기와 안 맞는 SKU·원문에서 부정된 품목은 LLM이 풀 수 없다
    rice = [{'sku': 'G1', 'name': '새청무 쌀 10kg'}, {'sku': 'G2', 'name': '새청무 쌀 4kg'}, {'sku': 'G3', 'name': '현미 4kg'}]
    pick4 = {'want': [{'item': '새청무', 'catalog_id': 'G2'}], 'exclude': [], 'confidence': 0.9}
    assert adjust_denied({'G2', 'G3'}, rice, pick4, text='새청무 쌀 10kg 결제서') == {'G2', 'G3'}
    assert size_conflict('새청무 쌀 4kg', '쌀 10kg') and not size_conflict('두부 300g', '두부 주세요')
    assert negated('총각김치', '총각김치는 안 사겠습니다') and not negated('김치', '총각김치 말고 김치')
    kt = '총각김치는 안 사겠습니다. 다른 김치 조건 괜찮은 상품이면 결제서 부탁합니다.'
    kref = {'allowed': {('kimchi', '김치'): '김치'}, 'info': (), 'refused': (('kimchi', '총각김치'),), 'hold': False, 'precise': False}
    llm = {'want': [{'item': '총각김치', 'catalog_id': None, 'checkout': True}], 'checkout_wanted': True, 'confidence': 0.9,
           'exclude': [{'item': '총각김치는', 'catalog_id': None}]}
    assert adjust_scope(kt, kref, llm, subjects)['refused'] == (('kimchi', '총각김치'),)
    # v3j: 재고 고정본으로 v1 양성 경로 — 신선한 재고·보류 없음·조건 없는 결제서 요청이면 그 SKU로 풀린다(쓰기 없이 read만 바꿔 끼움)
    import logic
    now = time.time(); u = {'unit': 'u3', 'sku': 'G00000003', 'name': '국산콩 연두부 300g', 'grade': 'B', 'kind': 'food', 'expires_at': now + 200 * 3600}
    fixed = {'stock.json': {'observed_at': now, 'units_by_sku': {'G00000003': [u]}}, 'checkout-reservations.json': {}}
    real_read, logic.read = logic.read, lambda path, default=None: fixed.get(Path(path).name, default)
    try:
        t = '국산콩 연두부 300g 재고 있으면 조건 괜찮으면 결제서 주세요'
        assert conditional_ready(t, [{'item': '연두부', 'catalog_id': 'G00000003', 'checkout': True}], {'exclude': []}, subjects, (), (), root=Path('state'), now=now)[0] == {('sku', 'g00000003'): t}
    finally:
        logic.read = real_read
