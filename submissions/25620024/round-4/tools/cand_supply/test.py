def test(run, kit):
    g = run.__globals__
    sku = g['SKU']
    cap = lambda plan, item: 100
    item = {'sku': sku, 'qty': 1, 'max_unit_cost': 10, 'top_up': True}
    plan = {'items': [item], 'generated_at': 90, 'valid_seconds': 100, 'max_total_credits': 100, 'max_stock_cost': 100}
    window = {'open': True, 'opens_at': 100, 'closes_at': 180}
    unit = {'sku': sku, 'unit': 'r1', 'grade': 'A', 'expires_at': 200, 'cost': 10}
    def check(units=(), rows=(), hold=(), now=120, p=plan, got=0, spent=0, window_spent=0):
        return g['missing_quote'](p, hold, units, rows, window, now, got, spent, window_spent, cap)
    assert check()
    assert not check(units=[unit])
    assert check(units=[unit], rows=[{'type': 'reservation', 'unit': 'r1', 'reserved_until': 150}])
    assert not check(units=[unit], rows=[{'type': 'reservation', 'unit': 'r1', 'reserved_until': 119}])
    assert check(units=[dict(unit, expires_at=119)])
    quote = {'type': 'supply', 'sku': sku, 'ts': 111, 'skipped': '견적 실패 429'}
    assert not check(rows=[quote])
    assert check(rows=[dict(quote, ts=99)])
    assert not check(rows=[dict(quote, skipped='단가 상한 초과', credits=12)])
    assert check(rows=[dict(quote, skipped='시간 부족: 다음 창')])
    assert not check(now=180) and not check(hold=[sku])
    assert check(hold=[sku], p=dict(plan, items=[dict(item, no_hold=True)]))
    assert not check(p=dict(plan, items=[]))
    assert not check(p=dict(plan, closeout_max={sku: 0}))
    assert not check(got=1) and not check(spent=100) and not check(window_spent=100)
    assert not check(units=[dict(unit, grade='C')], p=dict(plan, items=[dict(item, top_up=False)]))
    assert g['patch_source']('different implementation') is None
    from pathlib import Path
    actual = Path('tools/supply/logic.py').read_text(encoding='utf-8')
    patched = g['patch_source'](actual)
    assert patched is not None
    compile(patched, 'supply-candidate', 'exec')
    assert run({}, kit) == {'ok': True}
