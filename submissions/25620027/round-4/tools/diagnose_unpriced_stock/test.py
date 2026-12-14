def test(run, kit):
    identity = {'sku': 'test-sku', 'grade': 'B', 'unit': 'test-unit'}
    alert = dict(identity, id='test-alert', since=98000, last_at=99800, source='authenticated_inventory', final=None, floor=6100, cap=5800, reason='floor_above_ceiling')
    current = dict(identity, seen_at=99980, source='authenticated_inventory', final=None, floor=6100, cap=5800, owner_cap=5800, cost=5300, stock=True, held=False, p1_pending=False, higher_grade_bound=7200, exact_price=None)
    proof = dict(identity, cap=6100, price=6100, eligible=True)
    evidence = {'now': 100000, 'alert': alert, 'current': current, 'settlements': [dict(identity, at=99500, price=6100)], 'what_if': proof}
    assert run(evidence, kit) == {'reason': 'floor_above_ceiling_verified', 'proposal': 6100, 'alert_id': 'test-alert'}
    assert run(dict(evidence, alert=dict(alert, since=98001)), kit)['reason'] == 'insufficient_observation_window'
    assert run(dict(evidence, settlements=[dict(identity, at=13600, price=6100)]), kit)['proposal'] is None
    assert run(dict(evidence, what_if=dict(proof, unit='other')), kit)['proposal'] is None
    blocked = run(dict(evidence, current=dict(current, higher_grade_bound=6000, exact_price=6200)), kit)
    assert blocked['proposal'] is None
    assert 'higher_grade_bound' in blocked['reason'] and 'exact_price' in blocked['reason']
    return True
