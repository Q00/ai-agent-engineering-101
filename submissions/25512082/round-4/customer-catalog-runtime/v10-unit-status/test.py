"""customer_catalog v10 test: v9 regression + unit-level availability (the 12/07 03:11 이동수 miss)."""
from runpy import run_path
import httpx

V9_TEST = 'customer-catalog-runtime/v9-reservation-status/test.py'
ADDED = ('status', 'reserved', 'expiry_kst')
V9_VIEW = '''
def _v9_view(args, kit):
    out = run(args, kit)
    for m in out.get('matches', []):
        m.pop('reserved_units', None)
        for item in m.get('items', []):
            for k in %r:
                item.pop(k, None)
    return out
''' % (ADDED,)


def test(run, kit):
    run = run.__globals__.get('invoke', run)
    # 1. every v9 behaviour unchanged: the v9 test runs on v10 with only the v10-added fields removed
    exec(V9_VIEW, run.__globals__)
    run_path(V9_TEST)['test'](run.__globals__['_v9_view'], kit)
    env = run.__globals__
    now = 2_000_000
    old = dict(unit='u-0000000000a1', sku='G08f8a849', name='독도사랑 새청무 쌀 5kg', grade='B', expires_at=now + 900_000)
    new = dict(old, unit='u-0000000000b2', expires_at=now + 1_872_000)
    egg = dict(old, unit='u-0000000000c3', sku='Gab7c8b3d', name='유정란 20구', grade='C')
    files = {'card.json': {'products': [dict(old, price=10850, quantity=0), dict(new, price=12900, quantity=1),
                                        dict(egg, price=7000, quantity=0)]},
             'reservation-state.json': {'units': {old['unit']: {'phase': 'sent'}, egg['unit']: {'phase': 'legacy'}}},
             'offers.json': {old['unit']: 1}}
    request = httpx.Request('GET', 'https://market.ourolabs.ai/api/inventory')
    env['httpx'].get = lambda url, **k: httpx.Response(200, request=request, json={'units': [old, new, egg]})
    env['read'] = files.__getitem__

    class Clock:
        time = staticmethod(lambda: now)
        monotonic = staticmethod(lambda: 1)
    env['time'] = Clock

    class Stub:
        market = 'https://market.ourolabs.ai'
        def token(self, role):
            return 'test-token'

    for q in ('G08f8a849', '새청무 쌀', '새청무 쌀 B등급'):
        out = run({'queries': [q]}, Stub())
        m = out['matches'][0]
        # 2. same SKU, one reserved unit and one free unit: the free unit is named sellable, the reserved one is named reserved
        assert m['available'] == 1 and [i['unit'] for i in m['items']] == [new['unit']], (q, m)
        item = m['items'][0]
        assert item['status'] == 'available_now' and item['reserved'] is False and item['price'] == 12900
        assert m['reserved'] == 1 and m['reserved_units'] == [{'unit': old['unit'], 'phase': 'sent'}]
        assert new['unit'] not in str(m['reserved_units'])
        assert 'available_now' in out['reservation_note'] and '품절로 답하지 말' in out['reservation_note']
        # 3. expiry given as a KST string, so the model does not compute dates itself
        assert item['expiry_kst'] == '1970-02-15 04:33 KST'
    # 4. any product: a fully reserved SKU lists no sellable item and names the reserved unit
    m = run({'queries': ['유정란']}, Stub())['matches'][0]
    assert m['available'] == 0 and m['items'] == [] and m['reserved_units'] == [{'unit': egg['unit'], 'phase': 'legacy'}]
    # 5. a free unit queried by its own unit ID is sellable, a reserved unit ID is reserved
    assert run({'queries': [new['unit']]}, Stub())['matches'][0]['items'][0]['status'] == 'available_now'
    assert run({'queries': [old['unit']]}, Stub())['matches'][0]['items'] == []
    return 'v9 regression; per-unit status: free unit available_now, reserved units named by ID; expiry_kst; all products'
