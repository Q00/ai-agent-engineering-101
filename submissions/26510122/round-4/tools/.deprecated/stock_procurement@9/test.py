import json
from types import FunctionType


def test(run, kit):
    wrapper = run.__globals__
    prioritize = wrapper['_prioritize']
    now = 100000.0
    calls = []
    base_rows = []

    def item(name, category='General', cost=10, grade='A'):
        return {'name': name, 'category': category, 'kind': 'goods', 'cost': cost, 'grade': grade}

    def fixture_candidates(db, inv, catalog, chain, limits, timestamp):
        calls.append(catalog)
        rows = []
        seen = list(catalog)[:192] + list(inv['held']) + list(db)
        for sku in dict.fromkeys(seen):
            entry = catalog.get(sku, {})
            if entry.get('kind') != 'goods':
                continue
            pending_category = sum(qty for key, qty in db.items()
                                   if catalog.get(key, {}).get('category') == entry['category'])
            if (sku in inv['held'] or sku in db or pending_category >= 24
                    or not 5 <= entry['cost'] <= limits['spend_room'] or entry['grade'] != 'A'):
                continue
            rows.append({'sku': sku, 'name': entry['name'], 'category': entry['category'],
                         'tier': 'novel', 'options': [{'qty': 1, 'estimated_ceiling': entry['cost']}]})
        result = rows[:24]
        if catalog is full:
            base_rows[:] = result
        return result

    def summary(queries, **updates):
        value = {'schema': 'r4-customer-demand-summary.v1', 'round': 4, 'observed_at': now - 5,
                 'valid_until': now + 10, 'unique_people': None, 'windows': {},
                 'trial_terms': [{'canonical': 'Glass mug', 'queries': queries, 'request_events': 2,
                                  'distinct_questions': 2, 'last_seen': now - 6}]}
        value.update(updates)
        return value

    def missing():
        raise FileNotFoundError

    full = {f'base-{i}': item(f'Ordinary {i}') for i in range(192)}
    full['base-3'] = item('Glass Mug')
    full.update({'target': item('ＧＬＡＳＳ', 'Home > Mug'), 'partial': item('Glass Mugs'),
                 'wrong-field': dict(item('Plain'), description='Glass Mug'),
                 'off-grade': item('Glass Mug', grade='B'), 'too-low': item('Glass Mug', cost=1),
                 'too-high': item('Glass Mug', cost=1000), 'held': item('Glass Mug'),
                 'pending': item('Glass Mug'), 'category-full': item('Glass Mug', 'Kitchen'),
                 'category-pending': item('Plain spoon', 'Kitchen')})
    full.update({f'trial-{i}': item('Glass Mug') for i in range(10)})
    args = ({'pending': 1, 'category-pending': 24}, {'held': {'held'}}, full, (), {'spend_room': 50}, now)
    expected = fixture_candidates(*args)
    encode = lambda rows: json.dumps(rows, ensure_ascii=False, separators=(',', ':')).encode()
    for reader in (missing, lambda: None, lambda: summary(['glass mug'], valid_until=now),
                   lambda: summary(['glass mug'], observed_at=float('nan')),
                   lambda: summary(['glass mug'], valid_until=now + 150),
                   lambda: summary(['glass mug'], round=4.0), lambda: summary(['glass mug'], unique_people=2),
                   lambda: summary(['glass\nmug']), lambda: summary(['crystal tumbler'])):
        calls.clear()
        result = prioritize(fixture_candidates, reader)(*args)
        assert encode(result) == encode(expected) and calls == [full]

    for key, value in [('request_events', True), ('distinct_questions', 0), ('last_seen', now - 86401)]:
        invalid = summary(['glass mug'])
        invalid['trial_terms'][0][key] = value
        calls.clear()
        assert encode(prioritize(fixture_candidates, lambda: invalid)(*args)) == encode(expected)
        assert calls == [full]

    calls.clear()
    assert encode(prioritize(fixture_candidates, lambda: summary(['plain spoon']))(*args)) == encode(expected)
    assert len(calls) == 2
    calls.clear()
    reader = lambda: summary(['crystal tumbler', '  GLASS   MUG  '])
    result = prioritize(fixture_candidates, reader)(*args)
    skus = [row['sku'] for row in result]
    assert len(calls) == 2 and calls[0] is full
    subset = calls[1]
    assert subset['target'] is full['target']
    assert 'partial' not in subset and 'wrong-field' not in subset and 'category-pending' not in subset
    assert subset.get('category-pending') == {'category': 'Kitchen'}
    assert 'target' not in {row['sku'] for row in expected} and list(full).index('target') >= 192
    assert skus[:8] == ['base-3', 'target'] + [f'trial-{i}' for i in range(6)]
    assert len(skus) == len(set(skus)) == 24
    assert not set(skus) & {'off-grade', 'too-low', 'too-high', 'held', 'pending', 'category-full'}
    assert result[1] == {'sku': 'target', 'name': 'ＧＬＡＳＳ', 'category': 'Home > Mug',
                         'tier': 'novel', 'options': [{'qty': 1, 'estimated_ceiling': 10}]}
    no_room = (*args[:4], {'spend_room': 0}, now)
    assert prioritize(fixture_candidates, reader)(*no_room) == []

    # Run the production wrapper against an isolated, synthetic parent namespace.
    parent = {'candidates': fixture_candidates, 'capacity': object(), 'stock_plan': object(),
              'validate_quote': object(), 'stock_execute': object(), 'stock_reconcile': object(),
              'PER_CATEGORY': 24, 'END_BUFFER': 22}
    exec('def run(args, kit):\n    return args, kit, candidates(*args)', parent)
    before = dict(parent)
    isolated_globals = dict(wrapper, _load_parent=lambda: parent, _read_summary=reader)
    wrapped_run = FunctionType(run.__code__, isolated_globals)
    passed_args, passed_kit, proposed = wrapped_run(args, kit)
    assert passed_args is args and passed_kit is kit and proposed == result
    assert parent.keys() == before.keys() and parent['candidates'] is not before['candidates']
    assert all(parent[key] is value for key, value in before.items() if key != 'candidates')
