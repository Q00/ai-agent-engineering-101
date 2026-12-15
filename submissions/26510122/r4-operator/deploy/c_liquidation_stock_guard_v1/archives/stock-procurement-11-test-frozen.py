"""Synthetic R4 stock contract tests by OpenAI Codex gpt-6.2-sol."""
from contextlib import closing, contextmanager
from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


@contextmanager
def inside(path):
    previous = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)


def test(run, kit):
    assert kit.testing
    src = run.__globals__
    directory = Path(src['__file__']).absolute().parent
    old, prior = src['ancestors'](directory)
    sales = old['sales']
    v9_path, v9 = src['v9_files'](directory)
    src['namespace'](v9['test.py'], v9_path / 'test.py', 'stock9_test')['test'](prior['run'], kit)
    primary = src['primary_source'](directory)
    paths = (Path('host_inputs/fixture.py'), Path('codex-r4/fixture.py'), Path('fixture.py'))
    fixture_path = next(path for path in paths if path.is_file())
    public = src['namespace'](src['source'](fixture_path, src['FIXTURE_SHA']), fixture_path, 'stock_fixture')
    now = 1795983674.0
    entry = dict(sku='G0026722f', name='Travel Toothbrush', category='Personal Care', kind='goods', list_price=16000)
    holder = dict(entry, sku='G00267230', name='Travel Toothbrush Holder')
    toy = dict(entry, sku='G00267231', name='Rubber Dog Toy')
    debt, cash, gas = 1100000, 2300000, 210
    policy = dict(src['POLICY_FIXED'], policy_id='trial-a', starts_at=int(now)-10, ends_at=int(now)+300)

    def term(text):
        return dict(canonical=text, queries=[text.lower()], request_events=2, distinct_questions=2, last_seen=now-10)

    summary = dict(schema='r4-customer-demand-summary.v1', round=4, observed_at=now-5, valid_until=now+90,
                   unique_people=None, windows={}, trial_terms=[term('Travel Toothbrush')])
    assert src['health'](dict(summary, trial_terms=[]), now, prior) == []
    assert src['health'](dict(summary, observed_at=now-121, valid_until=now+1), now, prior) is None
    assert src['health'](dict(summary, round=4.0), now, prior) is None
    assert src['operating_policy'](dict(policy, new_sku_qty=True), now) is None
    try:
        src['decode']('{"x":1,"x":2}')
    except ValueError:
        pass
    else:
        raise AssertionError('accepted duplicate JSON key')

    class Market:
        def __init__(self, root):
            self.fixture = public['Fixture'](root, run=sales.run)
            self.wallet = self.fixture.kit.address('shop').lower()
            self.inv = dict(round=4, wallet=self.wallet, balance=cash, bankrupt_line=500000, storage_per_day=.12,
                            storage_due_with_next_lot=debt, next_dislike_fee=100, units=self.fixture.units,
                            restock=dict(open=True, opens_at=now-5, closes_at=now+175))
            self.items = {item['sku']: item.copy() for item in (entry, holder, toy)}
            self.quote_id = 'q-' + '1'*16
            self.changed_quote = None
            self.after_query = None
            self.quotes = 0
            self.acknowledge = False
            self.quoted_unit = None

        def snapshot(self):
            return deepcopy(self.inv)

        def catalog(self):
            return deepcopy(self.items)

        def chain(self):
            return public['COIN'], 100, 420, public['MARKET_WALLET']

        def get(self, path, *, params):
            return self.fixture.get(public['MOCK_MARKET'] + path, params=params).json()

        def rpc(self, method, *params):
            return self.fixture.post(public['MOCK_RPC'], json={'method': method, 'params': params}).json()['result']

        transaction = sales.Market.transaction

        def supply(self, request):
            storage = self.inv['storage_due_with_next_lot']
            if 'quote' in request:
                assert self.acknowledge and request['quote'] == self.quote_id
                unit = self.quoted_unit
                self.fixture.entry('supply', dict(shop=sales.SHOP, sku=unit['sku'], qty=1, tx_hash=request['tx_hash'],
                                                 units=[unit['unit']], total=unit['cost'], storage=storage, fees=0))
                self.inv['storage_due_with_next_lot'] = 0
                self.inv['balance'] -= storage + unit['cost'] + gas
                self.inv['units'].append(deepcopy(unit))
                return 503, None
            self.quotes += 1
            assert request['qty'] == 1
            unit = dict(self.items[request['sku']], unit='u-' + '1'*12, grade='A', cost=8000, expires_at=None, cert={})
            self.quoted_unit = unit
            total = unit['cost'] + storage
            quote = dict(quote=self.quote_id, total=total, goods=unit['cost'], storage=storage, forum_fees=0,
                         expires_in=120, units=[unit], pay=dict(to=public['MARKET_WALLET'], wei=str(total*public['COIN']),
                                                               data='0x' + src['sha'](self.quote_id.encode())))
            if self.changed_quote:
                self.changed_quote(quote)
            if self.after_query:
                self.after_query()
            return 402, quote

    def proof(path):
        record = json.loads((path / 'forge.json').read_bytes())
        files = {name: src['sha']((path / name).read_bytes()) for name in src['V9_PINS']}
        return dict(schema='r4-stock-liquidity-admission.v1', tool=src['NAME'], version=record['version'], files=files)

    def assert_profile(path):
        approved = proof(path)
        assert src['profile'](path, lambda: approved)
        assert not src['profile'](path, lambda: None)
        assert not src['profile'](path, lambda: dict(approved, version=float(approved['version'])))
        assert not src['profile'](path, lambda: dict(approved, version=approved['version']-1))
        for name in approved['files']:
            wrong = dict(approved['files'], **{name: '0'*64})
            assert not src['profile'](path, lambda: dict(approved, files=wrong))

    installed = (directory / 'forge.json').is_file()
    if installed:
        assert_profile(directory)
    state = Path('state/r4-benefits').absolute()
    state.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='stock-selftest-', dir=state) as tmp:
        root = Path(tmp).absolute()
        profile = root / 'profile'
        profile.mkdir()
        for version in (11, 23):
            (profile / 'permission.yml').write_bytes(src['permission_body'](version))
            for name in ('logic.py', 'test.py'):
                (profile / name).write_bytes(b'synthetic reviewed source')
            hashes = {name: src['sha']((profile / name).read_bytes()) for name in ('logic.py', 'test.py', 'permission.yml')}
            manifest = dict(tool=src['NAME'], version=version, kit='v5.1', sha256=hashes)
            (profile / 'forge.json').write_text(json.dumps(manifest), encoding='utf-8')
            assert_profile(profile)
        wrong = src['permission_body'](23).replace(b'  timeout: 155', b'  timeout: 155\n  exec: true')
        (profile / 'permission.yml').write_bytes(wrong)
        manifest['sha256']['permission.yml'] = src['sha'](wrong)
        (profile / 'forge.json').write_text(json.dumps(manifest), encoding='utf-8')
        try:
            src['profile'](profile, lambda: proof(profile))
        except ValueError:
            pass
        else:
            raise AssertionError('accepted extra capabilities')
        with inside(root):
            admission = Path('admission.json')
            admission.write_bytes(b'{}')
            admission.chmod(0o600)
            assert src['host_json'](admission, 8192, 0o400) is None
            admission.chmod(0o400)
            assert src['host_json'](admission, 8192, 0o400) == {}

        count = 0

        @contextmanager
        def scenario():
            nonlocal count
            count += 1
            path = root / str(count)
            path.mkdir(mode=0o700)
            market = Market(path)
            active = dict(policy=deepcopy(policy), summary=deepcopy(summary))
            stock = src['Stock'](old, prior, primary, True, lambda: active['policy'], lambda: active['summary'])
            with inside(path), closing(old['ledger'](market.wallet, market.fixture.db_path)) as db:
                with patch.dict(primary, DB=market.fixture.db_path.as_uri() + '?mode=ro', DIRECTORIES=('synthetic-cache',)):
                    yield stock, db, market, active

        def request(sku=entry['sku']):
            return dict(action='buy', reason='Synthetic one-unit trial', lines=[dict(sku=sku, qty=1)])

        def classify(labels):
            prepared = primary['run']({'op': 'prepare'}, kit)
            assert prepared['status'] == 'prepared', prepared
            results = [dict(id=pair['id'], match=labels.get(pair['sku'], 'unknown')) for pair in prepared['pairs']]
            record = dict(op='record', scope=prepared['scope'], results=results)
            assert primary['run'](dict(record, results=results[:-1]), kit) == {'status': 'ignored'}
            assert primary['run'](dict(record, scope='0'*64), kit) == {'status': 'ignored'}
            assert primary['run'](record, kit) == {'status': 'recorded'}
            assert primary['run']({'op': 'prepare'}, kit) == {'status': 'idle'}
            return prepared

        def prepare(stock, db, market):
            assert stock.context(db, market, now, 10) == {'status': 'matching_pending'}
            classify({entry['sku']: 'primary', holder['sku']: 'different_use'})
            draft = stock.context(db, market, now, 10)
            assert draft['status'] == 'draft'
            assert [item['sku'] for item in draft['context']['choices']] == [entry['sku']]
            assert 'lexical_choices' not in draft['context']
            assert all(line['sku'] == entry['sku'] for basket in draft['context']['alternatives'] for line in basket['lines'])
            assert stock.plan(db, market, now, draft['plan'], request(holder['sku']))['status'] == 'requested_match_unavailable'
            assert stock.plan(db, market, now, draft['plan'], request()) == {'status': 'ready', 'lines': 1}
            return draft['plan']

        def execute(stock, db, market, at=now, pay=None):
            with patch.object(src['time'], 'time', return_value=at):
                return stock.execute(db, market, at, pay or market.fixture.pay)

        with patch.object(src['time'], 'time', return_value=now):
            for insufficient_cash in (True, False):
                with scenario() as (stock, db, market, active):
                    if insufficient_cash:
                        market.inv['balance'] = debt - 1
                    else:
                        active['summary']['trial_terms'] = [term('Dog Food Pad')]
                    draft = stock.context(db, market, now, 10)
                    assert draft['status'] == 'draft' and draft['context']['choices'] == draft['context']['alternatives'] == []
                    assert primary['run']({'op': 'prepare'}, kit) == {'status': 'idle'}
                    assert execute(stock, db, market)['status'] == 'no_approved_open_plan'
                    assert market.fixture.sends == market.quotes == 0

            with scenario() as (stock, db, market, _):
                stock.admitted = False
                draft = stock.context(db, market, now, 10)
                ident = draft['plan']
                before = tuple(sales.one(db, 'SELECT * FROM stock_plan WHERE id=?', ident))
                assert draft['context']['finance'] == old['capacity'](db, market.snapshot(), now, market.chain())
                stock.admitted = True
                assert stock.context(db, market, now, 10)['status'] == 'draft_not_liquidity_scoped'
                assert stock.plan(db, market, now, ident, request())['status'] == 'draft_not_liquidity_scoped'
                assert tuple(sales.one(db, 'SELECT * FROM stock_plan WHERE id=?', ident)) == before
                stock.admitted = False
                assert stock.plan(db, market, now, ident, request())['status'] == 'ready'
                stock.admitted = True
                ready = tuple(sales.one(db, 'SELECT * FROM stock_plan WHERE id=?', ident))
                assert stock.context(db, market, now, 10)['status'] == 'ready'
                assert tuple(sales.one(db, 'SELECT * FROM stock_plan WHERE id=?', ident)) == ready
                assert execute(stock, db, market)['status'] == 'no_purchase'
                assert market.fixture.sends == 0 and stock.tag(db, ident) is None

            with scenario() as (stock, db, market, _):
                fake = market.fixture
                fake.add_unit(price=4500, cost=1200)
                checkout = fake.call({'text': '구매 ' + entry['sku']})
                fake.settle(checkout)
                assert fake.sync()['current']
                history = tuple(sales.one(db, 'SELECT id,status,market_order FROM sale'))
                assert history[1] == 'settled' and not market.inv['units']
                assert stock.context(db, market, now, 10)['status'] == 'matching_pending'
                classify({entry['sku']: 'primary', holder['sku']: 'different_use'})
                choices = stock.context(db, market, now, 10)['context']['choices']
                assert len(choices) == 1 and choices[0]['sku'] == entry['sku']
                assert choices[0]['tier'] == 'requested_trial' and choices[0]['options'][0]['qty'] == 1
                assert tuple(sales.one(db, 'SELECT id,status,market_order FROM sale')) == history

            with scenario() as (stock, db, market, _):
                assert stock.context(db, market, now, 10)['status'] == 'matching_pending'
                row = sales.one(db, 'SELECT * FROM stock_plan')
                stored = json.loads(row['choices'])
                assert stored['choices'] == stored['alternatives'] == []
                assert {item['sku'] for item in stored['lexical_choices']} == {entry['sku'], holder['sku']}
                assert stock.plan(db, market, now, row['id'], request())['status'] == 'matching_pending'
                descriptor = classify({holder['sku']: 'different_use'})
                assert descriptor['valid_until'] <= row['expires']
                assert {item['name'] for item in descriptor['pairs']} == {entry['name'], holder['name']}
                draft = stock.context(db, market, now, 10)
                assert draft['status'] == 'draft' and draft['context']['choices'] == draft['context']['alternatives'] == []
                assert stock.plan(db, market, now, row['id'], request())['status'] == 'requested_match_unavailable'
                cache = primary['read_cache']()
                for changed in (dict(cache, valid_until=descriptor['valid_until']+1), dict(cache, scope='0'*64),
                                dict(cache, results=[]), None):
                    with patch.dict(primary, read_cache=lambda: changed):
                        assert stock.context(db, market, now, 10)['status'] == 'matching_pending'
                        assert stock.plan(db, market, now, row['id'], request())['status'] == 'matching_pending'
                tag = stock.tag(db, row['id'])
                assert stock.classified(row, tag, stored, descriptor['valid_until']) is None
                stored['lexical_choices'][0]['name'] += ' Updated'
                assert stock.classified(row, tag, stored, now) is None

            with scenario() as (stock, db, market, active):
                for index in range(28):
                    sku = f'G{index:08x}'
                    market.items[sku] = dict(entry, sku=sku, name=f'Travel Toothbrush Model {index}')
                assert stock.context(db, market, now, 10)['status'] == 'matching_pending'
                descriptor = primary['run']({'op': 'prepare'}, kit)
                assert len(descriptor['pairs']) == 24
                classify({item['sku']: 'primary' for item in descriptor['pairs']})
                draft = stock.context(db, market, now, 10)
                choices = draft['context']['choices']
                assert len(choices) == 24 and draft['context']['limits']['lines'] == 3
                assert all(1 <= len(basket['lines']) <= 3 for basket in draft['context']['alternatives'])
                lines = [dict(sku=item['sku'], qty=1) for item in choices]
                for selection in (lines[:4], lines[:1]*2):
                    assert stock.plan(db, market, now, draft['plan'], dict(request(), lines=selection))['status'] == 'invalid_choice'
                active['summary']['trial_terms'] = [term('Rubber Dog Toy')]
                assert stock.plan(db, market, now, draft['plan'], request(lines[0]['sku']))['status'] == 'requested_match_unavailable'

            for field, replacement in [('name', 'Travel Toothbrush New'), ('category', 'Other'),
                                       ('list_price', 16001), ('kind', 'food')]:
                with scenario() as (stock, db, market, _):
                    stock.context(db, market, now, 10)
                    classify({entry['sku']: 'primary'})
                    ident = stock.context(db, market, now, 10)['plan']
                    market.items[entry['sku']][field] = replacement
                    assert stock.plan(db, market, now, ident, request())['status'] == 'requested_match_unavailable'
                    assert market.fixture.sends == market.quotes == 0

            with scenario() as (stock, db, market, active):
                ident = prepare(stock, db, market)
                def one_pay(to, wei, marker):
                    row = sales.one(db, 'SELECT * FROM stock_intent WHERE plan_id=?', ident)
                    assert row['state'] == 'sending' and row['total'] == debt + 8000
                    assert market.inv['storage_due_with_next_lot'] == debt and not market.inv['units']
                    assert wei == (debt + 8000) * public['COIN'] and to == public['MARKET_WALLET']
                    assert stock.spent(db, ident, '') == 8000 + gas + 240
                    return market.fixture.pay(to, wei, marker)
                assert execute(stock, db, market, pay=one_pay)['status'] == 'paid_pending_confirmation'
                assert execute(stock, db, market)['status'] == 'unresolved_prior_payment'
                assert market.inv['storage_due_with_next_lot'] == debt
                active['policy']['policy_id'] = 'different'
                market.acknowledge = True
                assert old['stock_reconcile'](db, market, now)['status'] == 'same_quote_tx_confirm_pending'
                assert old['stock_reconcile'](db, market, now+16)['status'] == 'arrived'
                assert market.inv['storage_due_with_next_lot'] == 0 and len(market.inv['units']) == 1
                assert stock.balances(db, market.snapshot(), now+16, market.chain())[0]['stock_cost'] == 8000
                active['policy']['policy_id'] = 'trial-a'
                assert execute(stock, db, market, now+16)['status'] == 'attempted'
                assert market.fixture.sends == market.quotes == 1

            def refuse_quote(change=None, after=None, setup=None):
                with scenario() as (stock, db, market, active):
                    if setup:
                        setup(market)
                    prepare(stock, db, market)
                    market.changed_quote = change
                    if after:
                        market.after_query = lambda: after(market, active)
                    assert execute(stock, db, market)['status'] == 'no_purchase'
                    assert market.fixture.sends == 0

            for key, value in [('to', '0x'+'4'*40), ('wei', '9'), ('data', '0x'+'9'*64)]:
                refuse_quote(lambda quote, key=key, value=value: quote['pay'].update({key: value}))
            for key, value in [('goods', 100001), ('total', 2000001), ('expires_in', 22), ('storage', debt-1)]:
                refuse_quote(lambda quote, key=key, value=value: quote.update({key: value}))
            refuse_quote(after=lambda market, active: market.inv.update(storage_due_with_next_lot=debt+1))
            refuse_quote(after=lambda market, active: market.inv.update(balance=debt-1))
            refuse_quote(after=lambda market, active: active['summary'].update(valid_until=now))
            refuse_quote(after=lambda market, active: active['policy'].update(ends_at=int(now)))
            refuse_quote(after=lambda market, active: active['summary'].update(trial_terms=[term('Travel Toothbrush Holder')]))
            refuse_quote(after=lambda market, active: market.items[entry['sku']].update(name='Travel Toothbrush Holder'))
            refuse_quote(after=lambda market, active: market.inv['units'].append(
                dict(entry, unit='u-held', grade='A', cost=8000, cert={}, expires_at=None)))

            def add_inventory(market, count, cost, category):
                for index in range(count):
                    market.inv['units'].append(dict(entry, sku=f'G{index:08x}', unit=f'u-extra-{index}', category=category,
                                                   grade='A', cost=cost, cert={}, expires_at=None))
            refuse_quote(after=lambda market, active: add_inventory(market, 10, 500000, 'Other'))
            refuse_quote(after=lambda market, active: add_inventory(market, 24, 1, entry['category']))

            def food(market):
                market.items[entry['sku']].update(kind='food', shelf_hours=12)
            refuse_quote(lambda q: q['units'][0].update(expires_at=now-1), setup=food)
            refuse_quote(lambda q: q['units'][0].update(expires_at=now+7200), setup=food)
            refuse_quote(lambda q: q['units'][0].update(expires_at=now+20000, grade='expired'), setup=food)

            with scenario() as (stock, db, market, active):
                ident = prepare(stock, db, market)
                def unknown(to, amount, marker):
                    market.fixture.pay(to, amount, marker)
                    raise TimeoutError('synthetic receipt timeout')
                assert execute(stock, db, market, pay=unknown)['status'] == 'payment_unknown'
                active['policy'] = None
                assert execute(stock, db, market, now+11)['status'] == 'unresolved_prior_payment'
                db.execute("UPDATE stock_intent SET state='sending' WHERE plan_id=?", (ident,))
                assert execute(stock, db, market, now+12)['status'] == 'unresolved_prior_payment'
                assert market.fixture.sends == 1 and market.inv['storage_due_with_next_lot'] == debt

            with scenario() as (stock, db, market, _):
                prepare(stock, db, market)
                market.after_query = lambda: db.execute("UPDATE stock_intent SET state='no_purchase' WHERE state='reserved'")
                assert execute(stock, db, market)['status'] == 'prepayment_reservation_no_longer_current'
                assert market.fixture.sends == 0

            with scenario() as (stock, db, market, _):
                ident = prepare(stock, db, market)
                db.execute("INSERT INTO stock_plan VALUES('past','past',?,0,1,0,1,'{}',NULL,'attempted')", (market.wallet,))
                db.execute("""INSERT INTO stock_intent(id,plan_id,sku,qty,quote,total,state,created)
                              VALUES('past','past',?,1,?,1,'arrived',0)""", (entry['sku'], market.quote_id))
                assert execute(stock, db, market)['status'] == 'no_purchase'
                assert market.fixture.sends == 0 and sales.one(db, 'SELECT status FROM stock_plan WHERE id=?', ident)['status'] == 'ready'

            with scenario() as (stock, db, market, _):
                prepare(stock, db, market)
                market.fixture.add_unit(price=4500, cost=1200)
                assert 'checkout_jwt' in market.fixture.call({'text': '구매 ' + entry['sku']})['data']
                sale = sales.one(db, 'SELECT * FROM sale LIMIT 1')
                db.execute("""INSERT INTO refund(sale_id,incoming,payer,wei,marker,transfer_wei,fee_wei,gas_wei,reason,status,requested)
                              VALUES(?,?,?,?,?,?,?,?,?,'pending_unknown',?)""",
                           (sale['id'], '0x'+'a'*64, public['BUYER'], '1', '0x'+'b'*64, '1', '0', '0', 'synthetic', now))
                assert execute(stock, db, market)['status'] == 'unresolved_refund_payment'
                assert market.fixture.sends == market.quotes == 0

            for merchandise, storage, accepted in ((99790, 1900000, True), (99791, 1899999, False),
                                                   (99790, 1900001, False)):
                with scenario() as (stock, db, market, _):
                    market.items[entry['sku']]['list_price'] = 200000
                    market.inv.update(balance=3000000, storage_per_day=0, storage_due_with_next_lot=storage)
                    _, quote = market.supply(dict(sku=entry['sku'], qty=1))
                    quote['goods'] = quote['units'][0]['cost'] = merchandise
                    quote['total'] = storage + merchandise
                    quote['pay']['wei'] = str(quote['total']*public['COIN'])
                    line = dict(market.items[entry['sku']], tier='requested_trial', qty=1, goods_ceiling=100000)
                    try:
                        checked = stock.liquidity_quote(db, quote, line, market.snapshot(), market.chain(), now, 'synthetic', '')
                    except sales.Unavailable:
                        assert not accepted
                    else:
                        assert accepted and checked['risk'] == 100000 and checked['total'] + gas == 2000000
                    assert market.fixture.sends == 0
    return dict(synthetic_scenarios=count, pinned_v9_test=True, installed_profile_checked=installed)
