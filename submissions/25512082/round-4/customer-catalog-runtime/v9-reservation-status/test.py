from concurrent.futures import ThreadPoolExecutor

import httpx


def test(run, kit):
    run = run.__globals__.get("invoke", run)
    env = run.__globals__
    now = 2_000_000
    rice = dict(unit='u-123456789abc', sku='G12345678', name='새청무 쌀 5kg',
                grade='B', expires_at=now+7200)
    kimchi = dict(rice, unit='u-abcdef012345', sku='Gabcdef01', name='한상궁김치 총각김치 2kg')
    records = [rice, kimchi]
    products = [dict(record, quantity=1, price=7990) for record in records]
    files = {'card.json': {'products': products}, 'reservation-state.json': {'units': {}},
             'offers.json': {}}
    request = httpx.Request('GET', 'https://market.ourolabs.ai/api/inventory')
    calls = []
    health = [200]

    def fake_get(url, **kwargs):
        calls.append(url)
        return httpx.Response(health[0], request=request, json={'units': records})

    class Stub:
        market = 'https://market.ourolabs.ai'
        def token(self, role):
            assert role == 'shop'
            return 'test-token'

    class Clock:
        time = staticmethod(lambda: now)
        monotonic = staticmethod(lambda: 1)

    env['httpx'].get = fake_get
    env['read'] = files.__getitem__
    env['time'] = Clock

    def ask(*queries):
        return run({'queries': list(queries)}, Stub())

    assert ask('새청무쌀')['matches'][0]['items'][0]['name'] == rice['name']
    assert len(calls) == 1
    assert [m['available'] for m in ask('G12345678', '총각김치', '세탁세제')['matches']] == [1, 1, 0]
    assert len(calls) == 2
    assert ask('한상궁 총각김치')['matches'][0]['available'] == 1
    assert ask('김수미 총각김치')['matches'][0]['available'] == 0
    assert ask(kimchi['unit'])['checkout'].startswith('checkout_offer')
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert all(x['matches'][0]['available'] == 1 for x in pool.map(ask, ['새청무','총각김치']*4))
    health[0] = 403
    assert ask('총각김치')['inventory_known'] is False
    health[0] = 200
    products[1]['price'] = 7690
    assert ask('총각김치')['matches'][0]['items'][0]['price'] == 7690
    files['reservation-state.json']['units'][kimchi['unit']] = {'phase': 'held'}
    assert ask('총각김치')['matches'][0]['available'] == 0
    files['reservation-state.json']['units'].clear()
    files['offers.json'][kimchi['unit']] = {}
    assert ask('총각김치')['matches'][0]['available'] == 0
    rice['expires_at'] = now+3600
    assert ask('새청무')['matches'][0]['available'] == 0
    fixtures = [
        ('진한 칼국수 2인분', 'u-000000000001'),
        ('순면 수건', 'u-000000000002'),
        ('검정 볼펜 2개', 'u-000000000003'),
        ('펜션 이용권', 'u-000000000004'),
        ('일반 치약 100g', 'u-000000000005'),
        ('성인용 칫솔 1개', 'u-000000000006'),
    ]
    for i, (name, unit) in enumerate(fixtures):
        row = dict(kimchi, unit=unit, sku=f'G{i+10:08x}', name=name)
        records.append(row)
        products.append(dict(row, quantity=1, price=1000))
    count = len(calls)
    result = ask('면', '펜', '치약과 칫솔')
    assert len(calls) == count + 1
    assert [m['query'] for m in result['matches']] == ['면', '펜', '치약', '칫솔']
    assert [m['items'][0]['name'] for m in result['matches']] == [
        fixtures[i][0] for i in (0, 2, 4, 5)]
    assert all(m['available'] == 1 for m in result['matches'])
    for query in ('치약 칫솔', '치약·칫솔', '치약 및 칫솔'):
        assert [m['query'] for m in ask(query)['matches']] == ['치약', '칫솔']
    count = len(calls)
    result = ask('총각김치', '!', None, '세탁세제')
    assert len(calls) == count + 1
    assert [m['query'] for m in result['matches']] == ['총각김치', '세탁세제']
    assert len(result['query_errors']) == 2
    count = len(calls)
    assert ask('★', '곰')['matches'] == []
    assert len(calls) == count
    import json
    import statistics
    from pathlib import Path
    from time import perf_counter_ns

    terms = ('세탁세제', '섬유유연제', '냉장 두부', '된장', '국수', '치약', '칫솔', '생수')
    for i, term in enumerate(terms):
        row = dict(kimchi, unit=f'u-{100+i:012x}', sku=f'G{100+i:08x}',
                   name=term + ' ' + '가' * 120)
        records.append(row)
        products.append(dict(row, quantity=1, price=7000+i))
    baseline = {'__name__': 'baseline'}
    old = Path('customer-catalog-runtime/v3/logic.py').read_text(encoding='utf-8')
    exec(compile(old, 'v3/logic.py', 'exec'), baseline)
    baseline.update(read=files.__getitem__, time=Clock)
    for n in range(1, 9):
        count = len(calls)
        result = ask(*terms[:n])
        assert len(calls) == count + 1
        for i, m in enumerate(result['matches']):
            assert m['query'] == terms[i] and m['available'] >= 1
        assert len(result['matches']) == n
        if n <= 4:
            assert result == baseline['run']({'queries': list(terms[:n])}, Stub())
    count = len(calls)
    r = ask(*terms)
    assert len(calls) == count + 1
    last = r['matches'][-1]['items'][0]
    assert (last['price'], last['grade'], last['quantity'], last['expires_at']) == (7007, 'B', 1, now+7200)
    assert 'checkout_offer' in r['checkout']
    count = len(calls)
    assert len(ask('치약과 칫솔', *terms[:6])['matches']) == 7
    assert len(calls) == count + 1
    mixed = ask('!', *terms[:7])
    assert len(mixed['query_errors']) == 1 and len(mixed['matches']) == 7

    def measure(fn, items):
        timings = []
        for _ in range(100):
            tick = perf_counter_ns()
            observation = json.dumps({'ok': True, 'result': fn({'queries': list(items)}, Stub())},
                                     ensure_ascii=False)
            timings.append((perf_counter_ns()-tick)/1_000_000)
        return observation, round(statistics.median(timings), 3)

    old4, st = measure(baseline['run'], terms[:4])
    new4, nt = measure(run, terms[:4])
    new8, et = measure(run, terms)
    assert old4 == new4 and len(new8) <= 6000
    assert json.loads(new8[:6000])['result']['matches'][-1]['items'][0]['price'] == 7007
    assert len(new8[:2000]) == 2000 < len(new8)
    egg = dict(rice, unit='u-9a58f8c4d2ff', sku='Gab7c8b3d',
               name='한계란 난각번호 1번 계란 무항생제 유정란 20구', grade='C', expires_at=now+7200)
    pub = dict(egg, price=6290, quantity=1)
    lookup = env['lookup']
    q = '한계란 난각번호 1번 무항생제 유정란 20구 C등급'
    assert lookup([q], [egg], {'products': [pub]}, {'units': {}}, {}, now)[0]['items'][0]['unit'] == egg['unit']
    assert lookup([q.replace('C등급', 'B등급')], [egg], {'products': [pub]}, {'units': {}}, {}, now)[0]['available'] == 0
    assert lookup([q], [egg], {'products': [pub]}, {'units': {egg['unit']: {}}}, {}, now)[0]['available'] == 0

    meal = dict(egg, unit='u-4d632ff7c55c', sku='G029cc05b',
                name='천일식품 볶음밥 250g x 10봉 (새우5+낙지5)', grade='B')
    records.append(meal)
    products.append(dict(meal, price=14750, quantity=1))
    before = len(calls)
    responses = ask('간편식', '즉석조리식품', '초밥', '자완무시', '소포장 간편식')['matches']
    assert len(calls) == before + 1
    assert [r['available'] for r in responses] == [1, 1, 0, 0, 0]
    assert '10봉' in responses[0]['category_option']
    assert responses[0]['expiry_kst']=='1970-01-24 14:33:20 KST'
    assert responses[1]['items'][0]['unit'] == meal['unit']
    files['reservation-state.json']['units'][meal['unit']] = {'phase': 'held'}
    assert ask('간편식')['matches'][0]['available'] == 0
    reserved = ask('천일식품 볶음밥 250g 10봉')
    match = reserved['matches'][0]
    assert match['available'] == 0 and match['reserved'] == 1 and match['items'] == []
    assert '품절로 답하지 말' in reserved['reservation_note']
    files['reservation-state.json']['units'][meal['unit']].update(
        phase='delivery_unknown', buyer='private_fixture', digest='private_digest')
    reserved = ask(meal['unit'])
    assert reserved['matches'][0]['reserved'] == 1
    assert 'private_fixture' not in str(reserved) and 'private_digest' not in str(reserved)
    meal['expires_at'] = now+3599
    assert 'reserved' not in ask(meal['unit'])['matches'][0]

    files['offers.json'].clear()
    before = len(calls)
    assert run({'query': '총각김치'}, Stub())['matches'][0]['available'] == 1
    assert run({'products': ['총각김치','치약']}, Stub())['matches'][1]['available'] >= 1
    assert len(calls) == before + 2
    combined = run({'sku': kimchi['sku'], 'query': '치약·칫솔'}, Stub())
    assert len(combined['matches']) == 3 and len(calls) == before + 3
    assert 'queries' in run({}, Stub())['error'] and len(calls) == before + 3
    return {'tests': 'v3 regression, 1–8 items, 8 in stock, partial failure, checkout handoff',
            'v3_4': [len(old4), st], 'v4_4': [len(new4), nt], 'v4_8': [len(new8), et]}
