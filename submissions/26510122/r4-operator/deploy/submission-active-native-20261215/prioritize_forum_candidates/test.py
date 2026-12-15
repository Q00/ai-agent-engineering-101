import json
from types import SimpleNamespace


def test(run, kit):
    logic = run.__globals__
    select = logic['select']
    validate = logic['validate']
    urgent_c = logic['urgent_c']
    near_expiry_c = logic['near_expiry_c']
    pack_fields = logic['pack_fields']
    grade_filter = logic['grade_filter']
    args = {'mode': 'context'}
    now = 1795983802

    def item(number, grade='C', expiry=None, **changes):
        base = {'sku': f'F{number:08x}', 'grade': grade, 'name': '상품', 'price': 9999,
                'category': '식품', 'expiry': expiry, 'certificate': True, 'spotlight_eligible': True}
        return dict(base, **changes)

    def pair(value):
        return {field: value[field] for field in ('sku', 'grade')}

    def snapshot(items, replies=(), history=True, allowed=True):
        return {'schema': 'outseop-r4.forum-candidates.v1', 'observed_at': now - 10,
                'valid_until': now + 60, 'spotlight_allowed': allowed, 'items': items,
                'reply_options': list(replies), 'own_spotlight_history': [
                    {'grade': 'C', 'category': '식품', 'at': now - 20},
                    {'grade': 'C', 'category': None, 'at': now - 30}] if history else []}

    def payload_size(result):
        return len(json.dumps(result, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8'))

    def evaluate(source):
        assert validate(source, now) is None
        result = select(source, now)
        assert result.keys() == {'status', 'spotlight_allowed', 'selection_policy', 'items', 'reply_options'}
        assert result['status'] == 'options'
        assert result['spotlight_allowed'] is source['spotlight_allowed']
        guard = result['selection_policy']
        assert guard.keys() == {'consecutive_c_guard'} and type(guard['consecutive_c_guard']) is bool
        assert len(result['items']) <= 16 and len(result['reply_options']) <= 8
        assert payload_size(result) <= 5500
        originals = {(row['sku'], row['grade']): row for row in source['items']}
        visible = set()
        for row in result['items']:
            key = row['sku'], row['grade']
            original = originals[key]
            assert key not in visible
            visible.add(key)
            assert row.keys() == original.keys() | {'pack_label', 'pack_count'}
            assert all(row[field] == original[field] for field in original if field != 'spotlight_eligible')
            if row['spotlight_eligible'] != original['spotlight_eligible']:
                assert original['spotlight_eligible'] is True and row['spotlight_eligible'] is False
                assert row['grade'] == 'C' and not urgent_c(original, now)
        for reply in result['reply_options']:
            original = next(option for option in source['reply_options'] if option['thread'] == reply['thread'])
            assert reply['request'] == original['request'] and reply['eligible']
            assert reply['eligible'] == [value for value in original['eligible'] if value in reply['eligible']]
            assert all((value['sku'], value['grade']) in visible for value in reply['eligible'])
        return result

    assert run({}, kit) == {'status': 'unavailable', 'reason': 'invalid_args'}
    assert run(dict(args, extra=True), kit) == {'status': 'unavailable', 'reason': 'invalid_args'}
    assert pack_fields('과자 ２개입') == ('explicit_small', 2)
    assert pack_fields('과자 4개입') == ('explicit_multi', 4)
    assert pack_fields('과자 2개 또는 3개') == ('unknown', None)
    assert pack_fields('소켓 포함 조명 2개') == ('unknown', None)
    assert grade_filter('A등급만 주세요.') == {'A'}
    assert grade_filter('C등급 제외해주세요.') == {'A', 'B'}
    assert grade_filter('B등급 또는 A등급 주세요.') == {'A', 'B'}
    assert grade_filter('A등급 이상') is None

    a = item(1, 'A', name='수건 2개입', category='생활')
    b = item(2, 'B', name='연필 3개입', category='문구')
    a_multi = item(3, 'A', name='수건 20개입', category='생활')
    a_other = item(4, 'A', name='전구 2개입', category='조명')
    furniture = item(5, name='원목 책상', category='가구', price=250000)
    chair = item(6, name='의자', category='가구', price=180000)
    chair_tied = item(7, name='다른 의자', category='가구', price=180000)
    blocked = item(8, name='진열장', category='가구', price=300000, spotlight_eligible=False)
    near = item(9, expiry=now + 86400, name='과자 2개입')
    later = item(10, expiry=now + 86401)
    food = [item(number, expiry=now + 21 * 86400, name='식품', category=f'식품 {number % 4}')
            for number in range(20, 70)]
    request = {'thread': 1, 'request': 'A등급 수건을 찾고 있어요.', 'eligible': [pair(a)]}
    blocked_request = {'thread': 2, 'request': '진열장을 찾고 있어요.', 'eligible': [pair(blocked)]}
    rows = food + [a_multi, a, b, a_other, near, later, chair_tied, chair, furniture, blocked]
    result = evaluate(snapshot(rows, [request, blocked_request], allowed=False))
    assert len(result['items']) == 16
    assert result['selection_policy'] == {'consecutive_c_guard': True}
    assert [pair(row) for row in result['items'][:3]] == [pair(near), pair(furniture), pair(chair)]
    assert [pair(row) for row in evaluate(snapshot(list(reversed(rows))))['items'][:3]] == [pair(near), pair(furniture), pair(chair)]
    by_sku = {row['sku']: row for row in result['items']}
    assert all(by_sku[row['sku']]['pack_label'] == 'explicit_small' for row in (a, b, a_other))
    assert by_sku[blocked['sku']]['spotlight_eligible'] is False
    assert result['reply_options'] == [request, blocked_request]
    assert len({row['category'] for row in result['items'] if row['sku'] in {value['sku'] for value in food}}) >= 2
    dilution = evaluate(snapshot(food + [a, b, furniture, chair], history=False))
    assert [pair(row) for row in dilution['items'][:2]] == [pair(furniture), pair(chair)]

    lower = item(11, expiry=now + 1200, name='과자 2개입')
    upper = item(12, expiry=float(now + 21600))
    over_six_hours = item(13, expiry=now + 21601)
    too_soon = item(14, expiry=now + 1199)
    blocked_urgent = item(15, expiry=now + 1200, spotlight_eligible=False)
    tied_lower = item(16, expiry=float(now + 1200), name='과자 2개 또는 3개')
    assert all(urgent_c(value, now) for value in (lower, tied_lower, upper))
    assert all(not urgent_c(value, now) for value in (over_six_hours, too_soon, blocked_urgent, near, a, furniture))
    assert all(near_expiry_c(value, now) for value in (lower, upper, over_six_hours, blocked_urgent, near))
    assert all(not near_expiry_c(value, now) for value in (too_soon, later, a, furniture))
    for expiry in (True, False, float('inf'), float('-inf'), float('nan'), str(now + 1200)):
        assert validate(snapshot([item(99, expiry=expiry)]), now) == 'invalid_snapshot'
    for expiry in (None, True, False, float('inf'), float('-inf'), float('nan'), str(now + 1200), now, now - 1):
        assert not urgent_c(item(99, expiry=expiry), now)
        assert not near_expiry_c(item(99, expiry=expiry), now)

    urgent_rows = [chair, blocked_urgent, a, b, upper, over_six_hours, too_soon, furniture, lower, tied_lower, near]
    near_request = {'thread': 3, 'request': '과자를 찾고 있어요.', 'eligible': [pair(near), pair(lower)]}
    result = evaluate(snapshot(urgent_rows, [near_request]))
    assert result['selection_policy'] == {'consecutive_c_guard': False}
    assert [pair(row) for row in result['items'][:3]] == [pair(lower), pair(tied_lower), pair(upper)]
    eligible_skus = {row['sku'] for row in result['items'] if row['spotlight_eligible']}
    assert eligible_skus == {row['sku'] for row in (a, b, lower, tied_lower, upper)}
    assert result['reply_options'] == [near_request]
    assert all(row['spotlight_eligible'] for row in (chair, furniture, over_six_hours, near))
    for source in (snapshot([lower, furniture, a], history=False), snapshot([lower, furniture])):
        result = evaluate(source)
        assert result['selection_policy'] == {'consecutive_c_guard': False}
        assert all(row['spotlight_eligible'] for row in result['items'])
    for expiry, expected in ((now + 21600, False), (now + 21601, True), (now + 86400, True), (now + 86401, True)):
        changed = dict(lower, expiry=expiry)
        result = evaluate(snapshot([changed, a, b, furniture]))
        assert result['selection_policy']['consecutive_c_guard'] is expected
        actual = next(row for row in result['items'] if row['sku'] == changed['sku'])
        assert actual['expiry'] == expiry
    ordinary = evaluate(snapshot([too_soon, b, a], [request]))
    assert ordinary['selection_policy'] == {'consecutive_c_guard': True}
    assert [pair(row) for row in ordinary['items']] == [pair(a), pair(b), pair(too_soon)]
    assert ordinary['reply_options'] == [request]

    long_food = [dict(row, name='가나다라 ' * 180) for row in food]
    long_result = evaluate(snapshot(long_food + [near, furniture, chair, a, b, blocked], [request, blocked_request]))
    assert len(long_result['items']) < 16
    assert [pair(row) for row in long_result['items'][:3]] == [pair(near), pair(furniture), pair(chair)]
    assert long_result['reply_options'] == [request, blocked_request]
    long_a = dict(a, name='가' * 1740 + ' 2개입')
    fits_both = evaluate(snapshot([long_a, a_other, b]))
    assert {row['sku'] for row in fits_both['items']} == {a_other['sku'], b['sku']}
    boundary_item = item(98, 'B', name='가구')
    slack = 5500 - payload_size(evaluate(snapshot([boundary_item])))
    exact = dict(boundary_item, name=boundary_item['name'] + '가' * (slack // 3) + 'x' * (slack % 3))
    assert payload_size(evaluate(snapshot([exact]))) == 5500
    assert evaluate(snapshot([dict(exact, name=exact['name'] + 'x')]))['items'] == []

    eight = [dict(request, thread=thread) for thread in range(1, 9)]
    assert evaluate(snapshot([a], eight))['reply_options'] == eight
    assert validate(snapshot([a], eight + [dict(request, thread=9)]), now) == 'invalid_snapshot'
    for bad in (snapshot([dict(a, price=True)]), snapshot([dict(a, price=0)]),
                snapshot([dict(a, certificate=1)]), snapshot([dict(a, cost=100)]),
                snapshot([a, a]), dict(snapshot([a]), storage='실온'),
                dict(snapshot([a]), schema='other'), dict(snapshot([a]), observed_at=True),
                snapshot([a], [dict(request, eligible=[pair(b)])]),
                snapshot([a, b], [dict(request, eligible=[pair(a), pair(a)])]),
                snapshot([a], [dict(request, eligible=[dict(pair(a), price=100)])])):
        assert validate(bad, now) == 'invalid_snapshot'
    assert validate(dict(snapshot([a]), valid_until=now), now) == 'stale_snapshot'
    assert validate(dict(snapshot([a]), observed_at=now + 1), now) == 'stale_snapshot'
    assert validate(dict(snapshot([a]), valid_until=now + 141), now) == 'stale_snapshot'
    assert validate(dict(snapshot([a]), valid_until=now + 140), now) is None

    original_source, original_time = logic['SOURCE'], logic['time']
    assert original_source.as_posix() == 'host_inputs/forum_candidates.json'

    class Source:
        def __init__(self, raw=None, error=None):
            self.raw = raw
            self.error = error

        def read_text(self, *, encoding):
            assert encoding == 'utf-8'
            if self.error is not None:
                raise self.error
            return self.raw

    try:
        logic['time'] = SimpleNamespace(time=lambda: now)
        valid = json.dumps(snapshot([a]))
        for source, reason in (
            (Source(error=FileNotFoundError()), 'input_missing'),
            (Source(error=UnicodeError()), 'invalid_snapshot'),
            (Source('{'), 'invalid_snapshot'),
            (Source(valid.replace('"price":', '"price": 1, "price":', 1)), 'invalid_snapshot'),
            (Source(valid.replace('"schema":', '"schema": "other", "schema":', 1)), 'invalid_snapshot'),
            (Source(json.dumps(dict(snapshot([a]), valid_until=now))), 'stale_snapshot'),
            (Source(json.dumps(snapshot([dict(a, rank=1)]))), 'invalid_snapshot'),
        ):
            logic['SOURCE'] = source
            assert run(args, kit) == {'status': 'unavailable', 'reason': reason}
        logic['SOURCE'] = Source(valid)
        assert run(args, kit) == evaluate(snapshot([a]))
    finally:
        logic['SOURCE'], logic['time'] = original_source, original_time
    return True
