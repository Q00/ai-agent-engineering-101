import base64
from contextlib import closing
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

import httpx
from eth_account import Account
from eth_account.messages import encode_defunct


def test_source_loading(wrapper, root):
    load = wrapper['pinned_imports']
    bad_source = wrapper['SourceIntegrity']
    clone = root / 'codex-r4'
    cache = clone / '__pycache__'
    cache.mkdir(parents=True)
    sources, caches = {}, {}
    for name, digest in wrapper['SOURCE_PINS'].items():
        filename = name + '.py'
        content = wrapper['pinned_bytes'](Path('codex-r4') / filename, digest)
        sources[clone / filename] = content
        (clone / filename).write_bytes(content)
        for tag in {'cpython-312', 'cpython-314', sys.implementation.cache_tag}:
            path = cache / f'{name}.{tag}.pyc'
            path.write_bytes(b'\x00invalid cached bytecode\xff' + name.encode())
            caches[path] = path.stat()
    policy, core = load(source_dir=clone)
    assert core.price_policy is policy
    assert Path(core.__file__) == (clone / 'dispatcher.py').resolve()
    policy, core, fixture = load(include_fixture=True, source_dir=clone)
    assert core.price_policy is policy
    assert Path(fixture.__file__) == (clone / 'fixture.py').resolve()
    assert {path: path.read_bytes() for path in sources} == sources
    for path, original in sources.items():
        path.write_bytes(original + b'\nraise AssertionError("tampered source ran")\n')
        try:
            load(include_fixture=True, source_dir=clone)
        except bad_source as error:
            assert 'digest mismatch' in str(error)
        else:
            raise AssertionError('tampered source accepted')
        finally:
            path.write_bytes(original)
        assert sys.modules['dispatcher'] is core
        assert sys.modules['price_policy'] is policy
        assert sys.modules['fixture'] is fixture
    assert {path: path.stat() for path in cache.iterdir()} == caches


def food_paths(run, wrapper, prior, core, original, root):
    fixture = original.Fixture(root, run=core.run)
    fixture.now = time.time()
    bank = Account.create()
    sku = 'F23579abc'
    reads, signatures = [], []
    catalog = [{'sku': sku, 'name': '가상 배칩 200g', 'kind': 'food', 'list_price': 5100, 'shelf_hours': 72}]
    chain = {'rpc': original.MOCK_RPC, 'chain_id': 450815, 'credit_wei': original.COIN,
             'market_address': bank.address, 'market_fee_bps': 100, 'network_fee_credits': 420}

    class OfflineKit(original.FakeKit):
        testing = True

        def sign_jwt(self, payload, role):
            signatures.append(deepcopy(payload))
            return super().sign_jwt(payload, role)

        def sign(self, *args):
            raise AssertionError('unexpected voucher signing')

        def pay(self, *args, **kwargs):
            raise AssertionError('unexpected payment')

    def get(url, *, params=None, headers=None, **kwargs):
        assert url.startswith(original.MOCK_MARKET + '/')
        path = url.removeprefix(original.MOCK_MARKET)
        reads.append(path)
        if path == '/api/catalog':
            return fixture.response(url, deepcopy(catalog))
        if path == '/api/chain':
            return fixture.response(url, deepcopy(chain))
        return fixture.get(url, params=params, headers=headers, **kwargs)

    def deny_post(*args, **kwargs):
        raise AssertionError('unexpected POST during checkout')

    fixture.kit = OfflineKit()
    fixture.kit.fixture_paths = fixture.db_path, root / 'snapshots'
    fixture.kit.fixture_clock = time.time
    fixture.kit.fixture_market = core.Market
    fixture.open().close()
    assert fixture.sync()['current']
    unit = fixture.add_unit('synthetic-v5', sku=sku, price=5100, cost=1200, grade='C')
    unit.update(kind='food', supplied_at=fixture.now - 10, expires_at=int(fixture.now) + 10000.25)
    certificate = {'unit': unit['unit'], 'sku': sku, 'shop': core.SHOP, 'kind': 'food',
                   'supplied_at': int(unit['supplied_at']) - 20, 'expires_at': unit['expires_at'], 'grade': None}

    def certify(**changes):
        body = certificate | changes
        signature = bank.sign_message(encode_defunct(primitive=wrapper['canonical'](body))).signature
        return dict(unit, cert={'cert': body, 'sig': base64.b64encode(signature).decode()})

    unit.update(certify())
    valid = wrapper['expiry_verified']
    bank_wallet = bank.address.lower()
    assert valid(unit, catalog[0], bank_wallet, fixture.now), 'fractional signed expiry failed direct verification'
    assert not prior.expiry_verified(unit, catalog[0], bank_wallet, fixture.now)
    for invalid in (certify(supplied_at=int(unit['supplied_at']) + 2), certify(supplied_at=0),
                    certify(unit='other-unit'), certify(sku='F00000000'), certify(shop='other-shop'),
                    certify(kind='goods'), certify(expires_at=unit['expires_at'] + 1),
                    certify(supplied_at=True), certify(expires_at=True),
                    dict(unit, cert=dict(unit['cert'], sig='bad!')), dict(unit, kind='goods'),
                    dict(unit, supplied_at=fixture.now + 1), dict(unit, supplied_at=float('inf')),
                    dict(unit, supplied_at=float('nan')), dict(unit, supplied_at=True)):
        assert not valid(invalid, catalog[0], bank_wallet, fixture.now)

    with patch.object(httpx, 'get', get), patch.object(httpx, 'post', deny_post):
        prepared = run({'op': 'prepare'}, fixture.kit)
        row, = prepared['rows']
        assert row['food_expiry_verified'] is True, 'prepare lost verified fractional expiry'
        assert row['price_credits'] != catalog[0]['list_price']
        stock = {'source_span': '재고 있음', 'kind': 'current_stock', 'operator': 'eq', 'value': True}
        wrap = {'source_span': '개별 포장', 'kind': 'individual_wrap', 'operator': 'eq', 'value': True}
        expiry = {'source_span': '소비기한', 'kind': 'market_food_expiry', 'operator': 'eq', 'value': True}

        def call(phrase, conditions, action='conditional_quote'):
            assent = '결제서 부탁' if action == 'conditional_quote' else None
            text = ' '.join(part for part in (sku, phrase, assent) if part)
            decision = {'action': action, 'product_span': sku, 'assent_span': assent,
                        'item': {'sku': sku, 'grade': 'C', 'price_credits': row['price_credits']},
                        'conditions': conditions}
            return run({'op': 'execute', 'snapshot': prepared['snapshot'], 'text': text,
                        'decision': decision, 'broker': {}}, fixture.kit)

        reads.clear()
        held = call('개별 포장과 소비기한', [wrap, expiry], 'hold')
        assert held['status'] == 'held' and held['payment_request'] == {'status': 'not_issued'}
        assert [entry['status'] for entry in held['condition_report']] == ['unknown', 'verified']
        fact, = held['verified_facts']
        assert fact['public_offer_price_credits'] == row['price_credits'] and 'price_credits' not in fact
        assert '대기할인·마일리지 적용 전' in held['reply']
        assert len(reads) == 3
        for phrase, conditions in (
            ('무가당 조건 충족 시', []), ('비건 조건 성립 시', []), ('무가당 조건 충족할 때만', []),
            ('비건 및 재고 있음 조건 충족 시', [stock]),
            ('나트륨 100mg 이하 조건 충족 시', []), ('당류 표시 기준 성립 시', []),
            ('subject to organic certification', []), ('only when certified organic', [])):
            result = call(phrase, conditions)
            assert result['status'] == 'held' and result['reason'] == 'missing_condition', result
            assert 'checkout_jwt' not in result['data']
        assert '/api/ledger' not in reads and not signatures
        with closing(fixture.open()) as db:
            for table in ('sale', 'account', 'ticket', 'allocation', 'lot', 'broker_commit', 'event'):
                assert db.execute('SELECT count(*) FROM ' + table).fetchone()[0] == 0

        prepared = run({'op': 'prepare'}, fixture.kit)
        assert prepared['status'] == 'prepared'
        reads.clear()
        stages = []

        def slow_get(*args, **kwargs):
            stages.append(len(signatures))
            time.sleep(1)
            return get(*args, **kwargs)

        with patch.object(httpx, 'get', slow_get):
            start = time.monotonic()
            issued = call('소비기한 조건 충족 시', [expiry])
            elapsed = time.monotonic() - start
        assert elapsed < 12, elapsed
        assert issued['status'] == 'issued', (issued.get('reason'), reads)
        expected = sorted(['/api/inventory', '/api/catalog', '/api/chain'])
        assert len(reads) == 7 and reads[0] == '/api/ledger', reads
        assert sorted(reads[1:4]) == expected == sorted(reads[4:7]), reads
        assert stages == [0] * 7 and len(signatures) == 1
        token = issued['data']['checkout_jwt']
        payload = prior.verified_jwt(token, fixture.kit.address('shop').lower())
        assert payload == signatures[0] and payload['unit'] == unit['unit'] and payload['price'] == row['price_credits']
        assert payload['cert']['cert']['expires_at'] == unit['expires_at']
        assert issued['condition_report'][0]['status'] == 'verified'

    with closing(fixture.open()) as db:
        sale, = db.execute('SELECT id,unit,base,status,jwt FROM sale').fetchall()
        assert tuple(sale) == (payload['id'], payload['unit'], row['price_credits'], 'issued', token)
        assert db.execute('SELECT count(*) FROM account').fetchone()[0] == 1
        assert db.execute('SELECT count(*) FROM lot').fetchone()[0] == 0
    fixture.now = time.time()
    marker = '0x' + core.digest(token)
    credit_fee = payload['price'] // 100
    incoming = fixture.transfer(original.BUYER, fixture.kit.address('shop'),
                                (payload['price'] - credit_fee - 210) * original.COIN, marker)
    fee = fixture.transfer(original.BUYER, bank.address, 2 * credit_fee * original.COIN, marker)
    fixture.settle(token, payment=incoming, fee=fee)
    assert fixture.sync()['current'] and fixture.sync()['current']
    with closing(fixture.open()) as db:
        lot, = db.execute('SELECT sale_id,amount,expires FROM lot').fetchall()
        assert tuple(lot) == (payload['id'], sale['base'] // 100, fixture.now + 7 * 86400)
        settled, = db.execute('SELECT status,jwt FROM sale').fetchall()
        assert tuple(settled) == ('settled', token)
        assert db.execute("SELECT count(*) FROM event WHERE kind='settled_and_earned'").fetchone()[0] == 1
    assert len(signatures) == 1 and fixture.sends == 0


def test(run, kit):
    assert kit.testing
    wrapper = run.__globals__
    prior = wrapper['prior_module']()
    root_path = wrapper['ROOT']
    root_path.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root_path) as directory:
        relative = Path(directory).resolve().relative_to(Path.cwd().resolve())
        test_source_loading(wrapper, relative)
    _, core, original = wrapper['pinned_imports'](include_fixture=True)
    original_suite = wrapper['prior_module']('test').test(run, kit)
    assert original_suite == {'original_checkout': True, 'mock_settlement': True, 'live_calls': 0}
    with tempfile.TemporaryDirectory(dir=root_path) as directory:
        relative = Path(directory).resolve().relative_to(Path.cwd().resolve())
        food_paths(run, wrapper, prior, core, original, relative)
    return dict(original_suite, quote_precedes_ownership=True, current_offer_read_only=True,
                hard_condition_coverage=True, cached_bytecode_ignored=True, tampered_source_denied=True,
                execute_gets=7, simulated_get_seconds=1, deadline_seconds=12,
                original_signature_and_reservation=True, seven_day_mileage_once=True)
