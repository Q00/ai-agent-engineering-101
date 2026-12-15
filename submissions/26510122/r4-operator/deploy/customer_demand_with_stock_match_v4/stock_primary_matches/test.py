"""Synthetic cache contract tests by OpenAI Codex gpt-6.2-sol."""
from copy import deepcopy
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


def test(run, kit):
    assert kit.testing
    src = run.__globals__
    build, primary = src['build_scope'], src['cached_primary']
    now = 100.0
    first = dict(sku='G0026722f', name='Glass Mug', category='Home > Kitchen', kind='goods',
                 list_price=4500, stock=0, pending=0, tier='novel', unit_ceiling=3000,
                 category_room=24, demand={}, margin_scenario={},
                 options=[dict(qty=1, target=1, scenario='novel', horizon_hours=None, estimated_ceiling=3000)],
                 requested_terms=['glass mug', '유리 머그'])
    rows = [first, dict(first, sku='G00267230', name='Glass Mug Holder'),
            dict(first, sku='G00267231', name='Opaque Catalog Name')]
    prepared = build('private-plan', 200.9, rows, now)
    assert set(prepared) == {'status', 'scope', 'valid_until', 'pairs'}
    assert prepared['valid_until'] == 200 and len(prepared['pairs']) == 3
    assert prepared['pairs'][0] == dict(id=prepared['pairs'][0]['id'], sku=first['sku'], name=first['name'],
                                       category=first['category'], kind=first['kind'], queries=first['requested_terms'])
    ids = [pair['id'] for pair in prepared['pairs']]
    assert len(set(ids)) == 3 and all(src['HEX'].fullmatch(ident) for ident in ids)
    assert build('private-plan', 200.9, deepcopy(rows), now) == prepared
    assert build('other-plan', 200.9, rows, now)['scope'] != prepared['scope']
    assert build('private-plan', 200.8, rows, now)['scope'] != prepared['scope']
    for change in ({'list_price': 4501}, {'requested_terms': ['mug']}, {'category': 'Kitchen'}, {'name': 'Mug'}):
        assert build('private-plan', 200.9, [dict(first, **change), *rows[1:]], now)['scope'] != prepared['scope']
    for invalid in ([], [first, first], rows * 9, [dict(first, requested_terms=['bad\nquery'])],
                    [dict(first, name='x'*513)], [dict(first, requested_terms=['x'*101])]):
        assert build('private-plan', 200.9, invalid, now) == {'status': 'idle'}
    assert build('private-plan', 200.9, rows, 200) == {'status': 'idle'}
    labels = [dict(id=ident, match=label) for ident, label in zip(ids, src['LABELS'])]
    cache = dict(schema=src['SCHEMA'], scope=prepared['scope'], valid_until=200, results=labels)
    assert primary(prepared, cache, now) == {ids[0]}
    assert primary(prepared, dict(cache, results=[dict(row, match='unknown') for row in labels]), now) == set()
    assert primary(prepared, cache, 200) is None
    assert primary(prepared, dict(cache, valid_until=201), now) is None
    request = dict(op='record', scope=prepared['scope'], results=labels)
    prepare = {'op': 'prepare'}
    idle = {'status': 'idle'}
    demand = Path(*src['DIRECTORIES'])
    with src['directory'](create=True):
        pass
    with TemporaryDirectory(dir=demand) as temp:
        active = [prepared]
        def draft(_now):
            return active[0]
        with patch.dict(src, DIRECTORIES=(*src['DIRECTORIES'], Path(temp).name), current=draft), patch.object(src['time'], 'time', return_value=now):
            assert run(prepare, kit) == prepared and src['read_cache']() is None
            assert run(request, kit) == {'status': 'recorded'}
            target = Path(temp) / src['CACHE']
            assert target.stat().st_mode & 0o777 == 0o600
            original = target.read_bytes()
            assert src['read_cache']() == cache
            assert run(prepare, kit) == run(prepare, kit) == idle
            for invalid_cache in (dict(cache, results=labels[:-1]), dict(cache, valid_until=201),
                                  dict(cache, results=[dict(labels[0], match='invalid'), *labels[1:]])):
                with patch.dict(src, read_cache=lambda: invalid_cache):
                    assert run(prepare, kit) == prepared
            assert run(dict(request, results=labels[::-1]), kit) == {'status': 'duplicate'}
            conflict = [dict(labels[0], match='unknown'), *labels[1:]]
            for invalid in (conflict, labels[:-1], labels + labels[:1], [labels[0]] * 3,
                            [dict(labels[0], id='f'*64), *labels[1:]], [dict(labels[0], match='yes'), *labels[1:]]):
                assert run(dict(request, results=invalid), kit) == {'status': 'ignored'}
            edited = build('private-plan', 200.9, [dict(first, list_price=4501), *rows[1:]], now)
            for changed in (edited, build('other-plan', 200.9, rows, now),
                            build('private-plan', 200.9, [dict(first, name='Mug'), *rows[1:]], now),
                            build('private-plan', 200.9, [dict(first, requested_terms=['mug']), *rows[1:]], now)):
                active[0] = changed
                assert run(prepare, kit) == changed
            active[0] = prepared
            with patch.dict(src, current=iter((prepared, edited)).__next__ if False else draft):
                with patch('builtins.id', wraps=id) if False else patch.dict(src, current=lambda _: next(changing)):
                    changing = iter((prepared, edited))
                    assert run(request, kit) == {'status': 'ignored'}
            active[0] = idle
            assert run(prepare, kit) == idle
            assert run(request, kit) == {'status': 'ignored'}
            assert target.read_bytes() == original and list(Path(temp).iterdir()) == [target]
            active[0] = prepared
            with patch.object(src['time'], 'time', return_value=200):
                assert run(prepare, kit) == idle
                assert run(request, kit) == {'status': 'ignored'}
            os.chmod(target, 0o644)
            assert run(prepare, kit) == prepared
            assert src['read_cache']() is None and run(request, kit) == {'status': 'ignored'}
            assert target.read_bytes() == original
            os.chmod(target, 0o600)
            assert run(prepare, kit) == idle

            for plan_id, match in (('unknown-plan', 'unknown'), ('different-use-plan', 'different_use')):
                active[0] = build(plan_id, 200.9, rows, now)
                assert run(prepare, kit) == active[0]
                results = [dict(id=pair['id'], match=match) for pair in active[0]['pairs']]
                assert run(dict(op='record', scope=active[0]['scope'], results=results), kit) == {'status': 'recorded'}
                saved = target.read_bytes()
                assert run(prepare, kit) == run(prepare, kit) == idle
                assert target.read_bytes() == saved
                assert src['read_cache']()['valid_until'] == 200
