import copy
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace


def prior_test(run, kit):
    now = 1795928865
    question = 'a' * 64
    text = 'Do you have dog food or toilet pads? If in stock, please send a signed checkout so I can pay. dog food also works.'
    catalog = {'observed_at': now - 1, 'valid_until': now + 149, 'round': 4, 'items': [
        {'sku': 'synthetic-a', 'name': 'Dog food', 'category': 'Kibble'},
        {'sku': 'synthetic-b', 'name': 'Toilet pads', 'category': 'Training pads'}]}
    with TemporaryDirectory() as directory:
        db_path = Path(directory) / 'demand.sqlite3'
        fixture = {'db_path': db_path, 'clock': now}
        local = SimpleNamespace(testing=True, customer_demand_fixture=fixture)

        def call(args):
            return run(args, local)

        def event(number, outcome='no_match', **updates):
            record = {'op': 'record', 'source': 'external_completed', 'event_ref': f'{number:064x}',
                      'question_hash': question, 'observed_at': now, 'source_text': text, 'outcome': outcome,
                      'interpretation': {'intent': 'conditional_purchase', 'groups': [{'relation': 'any_of', 'items': [
                          {'product_phrase': 'dog food', 'canonical': 'dog food', 'queries': ['dog food']},
                          {'product_phrase': 'toilet pads', 'canonical': 'toilet pads', 'queries': ['toilet pads']}]}],
                          'constraints': []}}
            record.update(updates)
            return record

        def summary():
            result = call({'op': 'summary'})
            assert result['status'] == 'ok', result
            body = result['summary']
            assert body['unique_people'] is None
            assert body['valid_until'] == fixture['clock'] + 150
            return body

        def exclude(*numbers):
            return call({'op': 'exclude', 'source': 'trusted_health_registry',
                         'event_refs': [f'{number:064x}' for number in numbers]})

        assert summary()['windows']['1h']['request_events'] == 0 and not db_path.exists()
        missing = event(90)
        missing['interpretation']['groups'][0]['items'][0]['queries'] = ['kibble']
        assert call(missing) == {'status': 'ignored'} and not db_path.exists()
        fixture['catalog_bytes'] = json.dumps(catalog).encode()
        first = event(1)
        first['interpretation']['groups'][0]['items'][0]['queries'].append('kibble')
        first['interpretation']['groups'][0]['items'][1]['queries'].append('training pads')
        assert call(first) == {'status': 'recorded', 'groups': 1, 'options': 2}
        stats = summary()
        assert stats['schema'] == 'r4-customer-demand-summary.v1' and stats['round'] == 4
        for window in stats['windows'].values():
            assert window['request_events'] == window['distinct_questions'] == 1
            assert window['outcomes'] == {'no_match': 1, 'offered': 0, 'held': 0, 'checkout': 0}
            assert [(p['canonical'], p['request_events']) for p in window['top_products']] == [('dog food', 1), ('toilet pads', 1)]
        assert stats['trial_terms'][0]['queries'] == ['dog food', 'kibble']
        assert call(first) == {'status': 'duplicate'}
        conflict = copy.deepcopy(first)
        conflict['outcome'] = 'checkout'
        conflict['question_hash'] = 'b' * 64
        assert call(conflict) == {'status': 'duplicate'}
        with closing(sqlite3.connect(db_path)) as db:
            assert db.execute('SELECT event_ref, question_hash, outcome FROM events').fetchall() == [(f'{1:064x}', question, 'no_match')]
            assert db.execute('SELECT relation FROM demand_groups').fetchall() == [('any_of',)]
            assert db.execute('SELECT COUNT(*) FROM options').fetchone() == (2,)
        assert call(event(2))['status'] == 'recorded'
        daily = summary()['windows']['24h']
        assert (daily['request_events'], daily['distinct_questions']) == (2, 1)
        assert all((p['request_events'], p['distinct_questions']) == (2, 1) for p in daily['top_products'])
        assert exclude(1, 1, 3) == {'status': 'ok', 'excluded': 2}
        assert exclude(1, 3) == {'status': 'ok', 'excluded': 0}
        assert call(event(3))['status'] == 'recorded'
        assert summary()['windows']['24h']['request_events'] == 1

        for number, product, outcome in [(4, 'bird seed', 'offered'), (5, 'cat litter', 'held'),
                                         (6, 'rabbit hay', 'checkout'), (7, 'fish flakes', 'no_match')]:
            record = event(number, outcome, source_text=f'Do you carry {product}? Under 20 credits, please. Under 20 credits.')
            record['interpretation']['groups'] = [{'relation': 'all_of', 'items': [
                {'product_phrase': product, 'canonical': product, 'queries': [product]}]}]
            if number == 7:
                record['interpretation']['constraints'] = [{'kind': 'price_max', 'source_span': 'Under 20 credits', 'value': '20 credits'}]
            assert call(record)['status'] == 'recorded'
        stats = summary()
        assert stats['windows']['1h']['outcomes'] == {'no_match': 2, 'offered': 1, 'held': 1, 'checkout': 1}
        assert {row['canonical'] for row in stats['windows']['1h']['top_products']} == {
            'dog food', 'toilet pads', 'bird seed', 'cat litter', 'rabbit hay', 'fish flakes'}
        assert {row['canonical'] for row in stats['trial_terms']} == {'dog food', 'toilet pads'}
        with closing(sqlite3.connect(db_path)) as db:
            assert db.execute('SELECT kind, value FROM constraints').fetchall() == [('price_max', '20 credits')]

        invalid = []
        foreign = event(10)
        foreign['interpretation']['groups'][0]['items'][0]['product_phrase'] = 'bird seed'
        invalid.append(foreign)
        foreign_constraint = event(11)
        foreign_constraint['interpretation']['constraints'] = [{'kind': 'grade', 'source_span': 'Grade A', 'value': 'A'}]
        invalid.append(foreign_constraint)
        private = event(12)
        private['interpretation']['groups'][0]['items'][0]['queries'] = ['buyer@example.test']
        invalid.append(private)
        private_field = event(13)
        private_field['interpretation']['groups'][0]['items'][0]['wallet'] = 'synthetic'
        invalid.append(private_field)
        ignored_intent = event(14)
        ignored_intent['interpretation']['intent'] = 'other'
        invalid.append(ignored_intent)
        invalid.extend([event(15, observed_at=now + 1), event(16, observed_at=now - 172801),
                        event(17, observed_at=True), event(18, observed_at=float('nan')), event(19, outcome=[]),
                        event(20, operator='trusted_health_registry')])
        for record in invalid:
            assert call(record) == {'status': 'ignored'}, record['event_ref']
        assert call({'op': 'exclude', 'source': 'external_completed', 'event_refs': [f'{2:064x}']}) == {'status': 'ignored'}
        assert call({'op': 'exclude', 'source': 'trusted_health_registry', 'event_refs': ['bad']}) == {'status': 'ignored'}
        assert summary()['windows']['24h']['request_events'] == 5

        older = event(21, observed_at=now - 90000)
        assert call(older)['status'] == 'recorded'
        assert summary()['windows']['24h']['request_events'] == 5
        boundary = event(22, observed_at=now - 3601)
        assert call(boundary)['status'] == 'recorded'
        stats = summary()
        assert stats['windows']['1h']['request_events'] == 5
        assert stats['windows']['6h']['request_events'] == 6
        fixture['clock'] = now - 1
        assert summary()['windows']['24h']['request_events'] == 1
        fixture['clock'] = now + 150
        stale = event(23)
        stale['interpretation']['groups'][0]['items'][0]['queries'] = ['kibble']
        assert call(stale) == {'status': 'ignored'}
        fixture['clock'] = now

        fail_ref = f'{24:064x}'
        with closing(sqlite3.connect(db_path)) as db, db:
            db.execute("CREATE TRIGGER synthetic_failure BEFORE INSERT ON options BEGIN SELECT RAISE(ABORT, 'synthetic sensitive failure'); END")
        assert call(event(24, source_text=text + ' transient synthetic marker')) == {'status': 'error'}
        with closing(sqlite3.connect(db_path)) as db, db:
            for table in ('events', 'demand_groups', 'options', 'constraints'):
                assert db.execute(f'SELECT COUNT(*) FROM {table} WHERE event_ref = ?', (fail_ref,)).fetchone() == (0,)
            assert text not in '\n'.join(db.iterdump())
        assert b'transient synthetic marker' not in db_path.read_bytes()
        assert summary()['windows']['24h']['request_events'] == 6

def test(run, kit):
    prior_test(run, kit)
    import tempfile, time
    from pathlib import Path
    previous=getattr(kit,'customer_demand_fixture',None)
    Path('state/r4-demand').mkdir(parents=True,exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(dir='state/r4-demand') as root:
            kit.customer_demand_fixture={'db_path':str(Path(root)/'demand.sqlite3'),'clock':time.time()}
            for i,word in enumerate(['펜','쌀','빵'],100):
                args={'op':'record','source':'external_completed','event_ref':f'{i:064x}',
                      'question_hash':'a'*64,'observed_at':time.time()-1,'source_text':word+' 있나요',
                      'outcome':'no_match','interpretation':{'intent':'inquiry','constraints':[],
                        'groups':[{'relation':'all_of','items':[{'product_phrase':word,'canonical':word,'queries':[word]}]}]}}
                assert run(args,kit)['status']=='recorded'
                assert run(args,kit)['status']=='duplicate'
            for i,word in enumerate(['a','1','@'],200):
                args.update(event_ref=f'{i:064x}',source_text=word+' 있나요',interpretation={
                  'intent':'inquiry','constraints':[], 'groups':[{'relation':'all_of','items':[
                  {'product_phrase':word,'canonical':word,'queries':[word]}]}]})
                assert run(args,kit)['status']=='ignored'
    finally:
        kit.customer_demand_fixture=previous
