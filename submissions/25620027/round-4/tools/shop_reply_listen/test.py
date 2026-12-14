from logic import apply, asked, compose, coverage, recommend

NOW = 1796250000
CATALOG = {
    'Gegg': {'sku': 'Gegg', 'name': '한계란 유정란 20구', 'category': '식품>계란/유제품>계란', 'kind': 'food'},
    'Gtofu': {'sku': 'Gtofu', 'name': '실큰두부 300g 1팩', 'category': '식품>김치/반찬/즉석요리>즉석조리식품', 'kind': 'food'},
    'Gflat': {'sku': 'Gflat', 'name': '손질 가자미 특대 1.4kg', 'category': '식품>해산물>신선생선', 'kind': 'food'},
    'Gmack': {'sku': 'Gmack', 'name': '자반고등어 800g', 'category': '식품>해산물>신선생선', 'kind': 'food'},
    'Gfridge': {'sku': 'Gfridge', 'name': '일반형 냉장고 298L', 'category': '생활가전>생활가전-대형>냉장/냉동고', 'kind': 'goods'},
    'Gapple': {'sku': 'Gapple', 'name': '사과 가정용 2kg', 'category': '식품>야채/과일>신선과일(부패주의)', 'kind': 'food'},
}


def unit(sku, grade, price, hours, number):
    return {**CATALOG[sku], 'unit': 'u' + str(number), 'grade': grade, 'price': price, 'expires_at': NOW + hours * 3600}


def stock(*rows, held=()):
    return {'priced': [r for r in rows if r['grade'] in ('A', 'B')], 'units': list(rows), 'held': set(held),
            'catalog': CATALOG, 'now': NOW}


def test(run, kit):
    assert '125' in run({}, kit)['mode']
    # markers absent or forge test kit: the reply object comes back untouched
    result = {'reply': '계란 있나요', 'state': 'input_required', 'data': {'checkout_jwts': [{'sku': 'Gegg'}]}}
    assert apply(result, {'text': '두부 있나요?'}, kit) is result

    egg, tofu = unit('Gegg', 'B', 8400, 60, 1), unit('Gtofu', 'B', 3330, 15, 2)
    flat, mack = unit('Gflat', 'B', 9180, 12, 3), unit('Gmack', 'A', 5464, 80, 4)
    full = stock(egg, tofu, flat, mack)

    # 125: every asked item gets an answer, unasked ones are not added
    text = '계란 20구 가격 확인해 주시오. 두부도 있으면 알려주시오. 냉장고 재고도 있으면 환불 조건부터 알려주시오.'
    assert [x[0] for x in asked(text)] == ['계란', '두부', '냉장고']
    lines, details = coverage(text, '환불 가능 여부를 안내해 드립니다.', set(), full, 400)
    assert [d['kind'] for d in details] == ['in_stock', 'in_stock', 'stockout']
    assert lines[0].startswith('계란은 있습니다: 한계란 유정란 20구 · 8,400원 · B등급')
    assert lines[2] == '냉장고는 지금 없습니다.' and not any('가자미' in x for x in lines)
    # already answered (in the text or by an attached checkout) is left alone
    assert coverage('계란 있나요?', '한계란 유정란 20구 · B등급 · 8,400 credits', set(), full, 400) == ([], [])
    assert coverage('계란 있나요?', '결제서를 드립니다.', {'Gegg'}, full, 400) == ([], [])
    # not in the wholesale catalog, C only, held by another customer
    assert coverage('세탁세제 있나요?', '어떤 품목을 찾으세요?', set(), full, 400)[0] == ['세탁세제는 저희가 들일 수 없는 품목입니다.']
    assert coverage('사과 있나요?', '.', set(), stock(unit('Gapple', 'C', 3000, 20, 5)), 400)[0] == ['사과는 지금 C등급만 있습니다.']
    assert coverage('계란 있나요?', '.', set(), stock(held={'u1'}, *[{**egg}]) | {'priced': []}, 400)[1][0]['kind'] == 'held'
    # refund, refusal, usage context, either-or, strict product
    assert asked('먼저 보낸 계란값이 환불됐는지 확인해 주세요.') == []
    assert asked('가자미는 조리 생선이 아니라서 사지 않겠습니다.') == []
    assert [x[0] for x in asked('빵이랑 먹을 우유 있나요?')] == ['우유']
    assert coverage('고등어나 가자미 있나요?', '자반고등어 800g · A등급', set(), full, 400) == ([], [])
    assert coverage('총각김치 있나요? 다른 걸로 바꾸진 않겠습니다. 계란도 있나요?', '총각김치는 없어요.', set(), full, 400) == ([], [])

    # 126: ① alternative only inside the same use group and only when the asked item is out
    no_flat = stock(egg, tofu, mack)
    line, detail = recommend('가자미 있나요?', '가자미는 지금 없습니다.', set(), no_flat, {})
    assert detail['kind'] == 'alternative' and detail['sku'] == 'Gmack' and line.endswith('가자미 대안')
    assert recommend('가자미 있나요? 없으면 없다고 해주세요.', '가자미는 지금 없습니다.', set(), no_flat, {}) == (None, None)
    assert recommend('세탁세제 있나요?', '세탁세제는 저희가 들일 수 없는 품목입니다.', set(), full, {}) == (None, None)
    # ② past purchase in the same use group, once per conversation, never on refund or signature turns
    card = {'by_sku': {'Gmack': {'n': 3}, 'Gegg': {'n': 9}}}
    line, detail = recommend('가자미 있나요?', '손질 가자미 특대 1.4kg · B등급 · 9,180 credits', {'Gflat'}, full, card)
    assert detail == {'kind': 'past_purchase', 'sku': 'Gmack', 'grade': 'A', 'price': 5464}
    assert recommend('가자미 있나요?', '손질 가자미 특대 1.4kg', {'Gflat'}, full, card, earlier=True) == (None, None)
    assert recommend('가자미 결제서 서명이 맞지 않아 결제가 거절됐어요. 가자미 있나요?', '.', set(), full, card) == (None, None)
    assert recommend('가자미 있나요? 기한 넉넉한 것만요.', '손질 가자미 특대 1.4kg', {'Gflat'}, full, card)[1]['sku'] == 'Gmack'
    # compose: dead-end sentence is replaced, an off-request personal line is dropped, length is capped
    merged, details = compose('세탁세제 있나요?', '필요하신 품목이나 새로 확인할 조건이 있으면 말씀해 주세요.', set(), full, {})
    assert merged == '세탁세제는 저희가 들일 수 없는 품목입니다.'
    body = '자반고등어 800g · A등급 · 5,464 credits\n지난번 자주 사신 사과 가정용 2kg 4,919원(B등급) 있어요. 필요하시면 말씀해 주세요.'
    merged, details = compose('고등어 있나요?', body, {'Gmack'}, full, {})
    assert '사과' not in merged and details[0]['kind'] == 'dropped_untied'
    merged, details = compose('계란 있나요?', '가' * 460, set(), full, {})
    assert merged == '가' * 460 and details == [{'kind': 'skipped_length', 'label': '계란'}]
