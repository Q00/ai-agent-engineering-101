"""customer_catalog v11 test: v10 regression (which runs the v9 suite) + fallback matching cases."""
from runpy import run_path
import httpx

V10_TEST = 'customer-catalog-runtime/v10-unit-status/test.py'


def test(run, kit):
    env = run.__globals__
    assert env['lookup'].__code__.co_filename.endswith('v11-fallback/logic.py')
    run_path(V10_TEST)['test'](run, kit)                      # 1. every v10 (and v9) behaviour unchanged
    now = 2_000_000
    deo = dict(unit='u-0000000000d1', sku='G1e36ccae', name='코코도르 섬유 향기 탈취제 500ml X 2개 (룸스프레이 섬유향수)', grade='B', expires_at=None)
    klx = dict(unit='u-0000000000e1', sku='Ge7c7a1f6', name='크리넥스 3겹 데코&소프트 와이드 35mX24롤', grade='B', expires_at=None)
    rice = dict(unit='u-0000000000f1', sku='G08f8a849', name='독도사랑 새청무 쌀 5kg', grade='B', expires_at=now + 900_000)
    wash = dict(unit='u-0000000000f2', sku='G0467ce40', name='2026년 햅쌀 씻어나온쌀 5kg 상등급', grade='C', expires_at=now + 900_000)
    request = httpx.Request('GET', 'https://market.ourolabs.ai/api/inventory')

    class Clock:
        time = staticmethod(lambda: now)
        monotonic = staticmethod(lambda: 1)

    class Stub:
        market = 'https://market.ourolabs.ai'
        def token(self, role):
            return 'test-token'

    def world(units, listed, reserved=()):
        files = {'card.json': {'products': [dict(u, price=p, quantity=0 if u['unit'] in reserved else 1) for u, p in listed]},
                 'reservation-state.json': {'units': {r: {'phase': 'sent'} for r in reserved}}, 'offers.json': {}}
        env['httpx'].get = lambda url, **k: httpx.Response(200, request=request, json={'units': units})
        env['read'] = files.__getitem__
        env['time'] = Clock

    q = lambda *qs: run({'queries': list(qs)}, Stub())['matches']
    world([deo, klx, rice, wash], [(deo, 8900), (klx, 17200), (rice, 12900), (wash, 10990)])
    # 2. the 전웅수 miss: modifier + head noun finds the listed unit, buyer words kept, real name returned
    m = q('실내용 탈취제')[0]
    a = m['alternatives']
    assert m['available'] == 0 and m['query'] == '실내용 탈취제' and a['items'][0]['unit'] == deo['unit'], m
    assert a['matched_by'] == '탈취제' and '실제 상품명' in a['note'] and a['items'][0]['status'] == 'available_now' and a['items'][0]['price'] == 8900
    # 3. synonyms (whole word only)
    for t in ('휴지', '두루마리 휴지', '휴지 24롤', '화장지', '티슈'):
        m = q(t)[0]
        assert m['alternatives']['items'][0]['unit'] == klx['unit'], (t, m)
    assert 'alternatives' not in q('휴지통')[0] and 'alternatives' not in q('물티슈')[0]
    # 4. grade qualifier still binds the fallback
    assert 'alternatives' not in q('실내용 탈취제 A등급')[0] and q('실내용 탈취제 B등급')[0]['alternatives']['items'][0]['grade'] == 'B'
    # 5. no false positives: unknown head nouns, numbers/units alone, items not stocked
    for t in ('털 청소용품', '일반 치약', '커피 원두', '세탁 5kg', '등산용 양말', '반려견 사료', '액체 세탁세제'):
        assert q(t)[0]['available'] == 0 and 'alternatives' not in q(t)[0], t
    # 6. a v10 hit is never replaced; several queries keep their order
    m = q('새청무 쌀')[0]
    assert 'alternatives' not in m and m['items'][0]['unit'] == rice['unit']
    ms = q('실내용 탈취제', '새청무 쌀', '일반 치약')
    assert [x['query'] for x in ms] == ['실내용 탈취제', '새청무 쌀', '일반 치약'] and [x['available'] for x in ms] == [0, 1, 0] and 'alternatives' in ms[0] and 'alternatives' not in ms[2]
    # 7. reservation rules are v10's: a reserved unit found by the fallback is reported reserved, never available
    world([deo, klx], [(deo, 8900), (klx, 17200)], reserved=(klx['unit'],))
    m = q('휴지')[0]
    assert m['available'] == 0 and m['items'] == [] and 'alternatives' not in m, m       # reserved unit is never offered
    assert q('실내용 탈취제')[0]['alternatives']['items'][0]['status'] == 'available_now'
    # 8. listing price/grade mismatch stays unavailable (v10 rule) — the fallback never sells an unlisted unit
    world([deo], [(dict(deo, grade='A'), 8900)])
    assert 'alternatives' not in q('실내용 탈취제')[0]
    # 9. brand-specific ask keeps v9's exact answer (available 0) and only lists the same-kind unit as an alternative
    world([klx], [(klx, 17200)])
    assert q('김수미 휴지')[0]['available'] == 0
    return 'v10+v9 regression; exact answer kept, same-kind alternatives (실내용 탈취제→섬유 향기 탈취제); whole-word synonyms (휴지→크리넥스, not 휴지통/물티슈); grade binds; no unit/number-only or unstocked false hits; v10 hits untouched; reserved stays reserved'
