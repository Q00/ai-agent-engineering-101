import base64
from contextlib import closing
from copy import deepcopy
import hashlib
from pathlib import Path
import tempfile

from eth_account import Account
from eth_account.messages import encode_defunct


def test(run, kit):
    # forge_runner executes logic in a private namespace. Use that exact run's helpers.
    wrapper = run.__globals__
    root_path = wrapper['ROOT']
    canonical = wrapper['canonical']
    expiry_verified = wrapper['expiry_verified']
    _, core, original = wrapper['pinned_imports'](include_fixture=True)
    root_path.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root_path) as directory:
        root = Path(directory)
        # Fixture.open and Fixture.market resolve names from the original issuer.
        fixture = original.Fixture(root, run=core.run)
        fixture.now = 1700000000.0
        bank, wrong = Account.create(), Account.create()
        sku, title = 'F13579abc', '가상 레몬칩 27g x 10개'
        catalog = [{'sku': sku, 'name': title, 'category': 'food', 'kind': 'food', 'list_price': 4500, 'shelf_hours': 72}]
        chain = {'rpc': original.MOCK_RPC, 'chain_id': 450815, 'credit_wei': original.COIN, 'market_address': bank.address,
                 'market_fee_bps': 100, 'network_fee_credits': 420}
        signatures, reads = [], []

        class TestKit(original.FakeKit):
            testing = True
            mode = 'valid'

            def sign(self, value, role):
                raise AssertionError('voucher reached the signer')

            def sign_jwt(self, payload, role):
                signatures.append(deepcopy(payload))
                if self.mode == 'malformed':
                    return 'bad.token.parts'
                if self.mode == 'different':
                    return super().sign_jwt(dict(payload, price=payload['price'] + 1), role)
                if self.mode == 'wrong_wallet':
                    return original.FakeKit().sign_jwt(payload, role)
                return super().sign_jwt(payload, role)

            def pay(self, *args, **kwargs):
                raise AssertionError('wallet transfer reached the fixture')

        class OfflineMarket(core.Market):
            def get(self, path, *, params=None, auth=False):
                reads.append(path)
                if path == '/api/catalog':
                    return deepcopy(catalog)
                if path == '/api/chain':
                    return deepcopy(chain)
                assert path in ('/api/ledger', '/api/inventory'), path
                headers = {'authorization': 'Bearer ' + self.kit.token('shop')} if auth else None
                response = fixture.get(original.MOCK_MARKET + path, params=params, headers=headers)
                response.raise_for_status()
                return deepcopy(response.json())

            def rpc(self, method, *params):
                response = fixture.post(original.MOCK_RPC, json={'method': method, 'params': list(params)})
                response.raise_for_status()
                return deepcopy(response.json()['result'])

        fixture.kit = TestKit()
        fixture.kit.fixture_market = OfflineMarket
        fixture.kit.fixture_clock = lambda: fixture.now
        fixture.kit.fixture_paths = fixture.db_path, root / 'snapshots'
        market = OfflineMarket(fixture.kit)
        fixture.open().close()

        def certify(stock, signer=bank, **changes):
            body = {'unit': stock['unit'], 'sku': stock['sku'], 'shop': core.SHOP, 'kind': 'food',
                    'expires_at': stock['expires_at'], 'supplied_at': int(stock['supplied_at']), 'grade': None}
            body.update(changes)
            signed = signer.sign_message(encode_defunct(primitive=canonical(body)))
            stock['cert'] = {'cert': body, 'sig': base64.b64encode(signed.signature).decode()}
            return stock

        def add_food(identifier):
            unit = fixture.add_unit(identifier, sku=sku)
            unit.update(kind='food', supplied_at=fixture.now - 16.5, expires_at=int(fixture.now) + 100000)
            return certify(unit)

        def counts():
            with closing(fixture.open()) as db:
                return tuple(db.execute('SELECT count(*) FROM ' + table).fetchone()[0]
                             for table in ('sale', 'account', 'ticket', 'allocation', 'lot', 'broker_commit', 'event'))

        def prepare():
            result = run({'op': 'prepare'}, fixture.kit)
            assert result['status'] == 'prepared', result
            assert result['payment_request'] == {'status': 'not_issued'}
            assert result['valid_until'] - result['observed_at'] == 90
            assert {'/api/inventory', '/api/catalog', '/api/chain'} <= set(reads)
            return result

        def cond(span, kind, value=True, op='eq'):
            return {'source_span': span, 'kind': kind, 'operator': op, 'value': value}

        def execute(snapshot, phrase='', conditions=(), assent='결제서 부탁', product=sku, broker=None,
                    price=4500, grade='A', action='conditional_quote', text=None):
            incoming = text if text is not None else ' '.join(value for value in (product, phrase, assent) if value)
            decision = {'action': action, 'item': {'sku': sku, 'grade': grade, 'price_credits': price},
                        'product_span': product, 'conditions': list(conditions), 'assent_span': assent}
            return run({'op': 'execute', 'snapshot': snapshot['snapshot'], 'text': incoming,
                        'decision': decision, 'broker': broker or {}}, fixture.kit)

        def no_issue(result, reason=None):
            assert result['status'] == 'held', result
            assert result['payment_request'] == {'status': 'not_issued'} and 'checkout_jwt' not in result['data']
            if reason is not None:
                assert result['reason'] == reason, result
            return result

        food = add_food('u-synthetic-1')
        assert expiry_verified(food, catalog[0], bank.address.lower(), fixture.now)
        for changes in ({'sku': 'Fabcdef01'}, {'unit': 'u-other'}, {'shop': 'other-shop'}, {'kind': 'goods'},
                        {'expires_at': food['expires_at'] + 1}, {'supplied_at': int(food['supplied_at']) + 1}):
            assert not expiry_verified(certify(deepcopy(food), **changes), catalog[0], bank.address.lower(), fixture.now)
        assert not expiry_verified(certify(deepcopy(food), wrong), catalog[0], bank.address.lower(), fixture.now)
        assert not expiry_verified(dict(food, kind='goods'), catalog[0], bank.address.lower(), fixture.now)
        assert not expiry_verified(dict(food, expires_at=None), catalog[0], bank.address.lower(), fixture.now)
        assert not expiry_verified(food, dict(catalog[0], kind='goods'), bank.address.lower(), fixture.now)
        assert not expiry_verified(food, catalog[0], bank.address.lower(), food['expires_at'])

        baseline = counts()
        first = prepare()
        assert counts() == baseline and not signatures and '/api/ledger' not in reads
        row, = first['rows']
        assert row == {'sku': sku, 'name': title, 'grade': 'A', 'kind': 'food', 'price_credits': 4500,
                       'min_price_credits': row['min_price_credits'], 'expires_at': food['expires_at'], 'food_expiry_verified': True}
        snapshots = root / 'snapshots'
        file = snapshots / (first['snapshot'] + '.json')
        assert snapshots.stat().st_mode & 0o777 == 0o700 and file.stat().st_mode & 0o777 == 0o600
        assert hashlib.sha256(file.read_bytes()).hexdigest() == first['snapshot']
        reads.clear()
        wrap = cond('낱개 포장', 'individual_wrap')
        weight = cond('27g', 'listing_weight_g', 27)
        expiry = cond('소비기한', 'market_food_expiry')
        result = no_issue(execute(first, '27g 낱개 포장', [weight, wrap], assent=None, action='hold'), 'model_hold')
        assert [entry['status'] for entry in result['condition_report']] == ['verified', 'unknown']
        assert result['verified_facts'][0]['listing_count'] == 10
        assert reads and '/api/ledger' not in reads and counts() == baseline and not signatures

        for message in (f'{sku} 결제서 부탁하고 싶었지만 취소합니다', f'{sku} 결제서 부탁은 철회합니다',
                        f'{sku} “결제서 부탁”이라고 했지만 요청하지 않았습니다.',
                        f'{sku} 지난주에 요청했고 오늘은 견적만 확인합니다. 결제서 부탁.',
                        f'{sku} 결제서 부탁?', f'{sku} 결제서 부탁이라고 해도 되나요?',
                        f'{sku} 결제서 부탁. 결제는 하지 않겠습니다.', f'{sku} 결제서 부탁. 확인만 합니다.',
                        f'{sku} 수수료 포함 총액 4500 크레딧이면 결제서 부탁', f'{sku} 또는 F33333333 결제서 부탁',
                        f'F33333333 제외하고 {sku} 결제서 부탁', f'{sku} 개별 포장이면 결제서 부탁',
                        f'{sku} 무설탕이면 결제서 부탁', f'{sku} 비건이고 재고가 있으면 결제서 부탁',
                        f'{sku} 나트륨 100mg 이하인 경우 결제서 부탁'):
            no_issue(execute(first, text=message))
        no_issue(execute(first, '비건이고 재고가 있으면', [cond('재고가 있', 'current_stock')]))
        no_issue(execute(first, text=f'{sku} 상품 정보 문의', assent=None))
        no_issue(execute(first, text='그 상품 결제서 부탁', product=None))
        no_issue(execute(first, grade='B'))
        no_issue(execute(first, price=4501))
        no_issue(execute(first, '27g이면', [cond('27g', 'listing_weight_g', 20)]))
        no_issue(execute(first, '소비기한을 확인하면'))
        weak = '소비기한 최소 90일 이상 남으면'
        no_issue(execute(first, weak, [cond(weak, 'market_food_expiry')]))
        no_issue(execute(first, weak, [expiry]))
        no_issue(execute(first, '남은 90일 이상', [cond('남은 90일 이상', 'remaining_seconds', 43200, 'gte')]))
        for phrase, requirement in (('제조사 소비기한', cond('제조사 소비기한', 'manufacturer_expiry')), ('낱개 포장', wrap)):
            result = no_issue(execute(first, phrase, [requirement]))
            assert result['condition_report'][0]['status'] == 'unknown'
            assert result['verified_facts'][0]['listing_count'] == 10
        food['grade'] = 'B'
        no_issue(execute(first))
        food['grade'] = 'A'
        saved = deepcopy(food['cert'])
        certify(food, wrong)
        assert prepare()['rows'][0]['food_expiry_verified'] is False
        no_issue(execute(first, '소비기한 확인되면', [expiry]))
        food['cert'] = saved
        food['list_price'] += 1
        no_issue(execute(first))
        food['list_price'] -= 1
        no_issue(execute(dict(first, snapshot='a' * 64)), 'snapshot_missing')
        contents = file.read_bytes()
        file.write_bytes(contents + b' ')
        no_issue(execute(first), 'snapshot_integrity')
        file.write_bytes(contents)
        fixture.advance(90)
        no_issue(execute(first), 'snapshot_stale')
        assert counts() == baseline and not signatures

        active = prepare()
        with closing(fixture.open()) as db:
            db.execute("INSERT INTO ticket VALUES(?,?,NULL,?,?,?,NULL,'waiting')", ('f' * 64, sku, fixture.now, fixture.now + 10, 45))
        queued = counts()
        no_issue(execute(active), 'queue_or_reservation')
        assert counts() == queued and not signatures
        fixture.advance(11)
        for mode in ('malformed', 'different', 'wrong_wallet'):
            fixture.kit.mode = mode
            no_issue(execute(active, broker={'commit': 'synthetic:first'}), 'invalid_checkout_signature')
            assert counts() == queued
        fixture.kit.mode = 'valid'
        signatures.clear()
        conditions = [expiry, cond('남은 12시간 이상', 'remaining_seconds', 43200, 'gte'), weight,
                      cond('10개', 'listing_count', 10), cond('4500 크레딧 이하', 'price_credits', 4500, 'lte'), cond('A급', 'grade', 'A')]
        agreement = '레몬칩 소비기한 남은 12시간 이상, 27g 10개, A급, 4500 크레딧 이하 확인되면 결제서 부탁. 확인 전에는 결제하지 않음'
        result = execute(active, conditions=conditions, product='레몬칩', broker={'commit': 'synthetic:first'}, text=agreement)
        assert result['status'] == 'issued', result.get('reason')
        assert result['payment_request'] == {'status': 'issued'}
        assert all(entry['status'] == 'verified' for entry in result['condition_report'])
        assert len(signatures) == 1 and counts()[:2] == (1, 1)
        token = result['data']['checkout_jwt']
        right = original.Fixture.right(result)
        assert original.Fixture.payload(token)['price'] == 4500
        with closing(fixture.open()) as db:
            assert db.execute("SELECT count(*) FROM sale WHERE status='issued'").fetchone()[0] == 1
        assert prepare()['rows'] == []
        issued = counts()
        no_issue(execute(active))
        no_issue(execute(active, broker={'right': right, 'commit': 'synthetic:first'}))
        replay = execute(active, product='그 상품', broker={'right': right, 'requested_sku': sku})
        assert replay['status'] == 'issued' and replay['data']['checkout_jwt'] == token, replay.get('reason')
        no_issue(execute(active, '4499 크레딧 이하', [cond('4499 크레딧 이하', 'price_credits', 4499, 'lte')], broker={'right': right}))
        food['grade'] = 'B'
        no_issue(execute(active, broker={'right': right}))
        food['grade'] = 'A'
        assert counts() == issued and len(signatures) == 1

        marker = '0x' + hashlib.sha256(token.encode()).hexdigest()
        incoming = fixture.transfer(original.BUYER, market.wallet, (4500 - 45 - 210) * original.COIN, marker)
        fee = fixture.transfer(original.BUYER, bank.address, 90 * original.COIN, marker)
        fixture.settle(token, payment=incoming, fee=fee)
        add_food('u-synthetic-2')
        second = prepare()
        before = counts()
        no_issue(execute(second, '4500 크레딧', [cond('4500 크레딧', 'price_credits', 4500)], broker={'right': right}))
        assert counts()[:4] == before[:4] and counts()[4] == 1 and len(signatures) == 1
        with closing(fixture.open()) as db:
            assert db.execute('SELECT amount FROM lot').fetchone()[0] == 45
            assert db.execute("SELECT count(*) FROM sale WHERE status='settled'").fetchone()[0] == 1
        discounted = execute(second, '4455 크레딧', [cond('4455 크레딧', 'price_credits', 4455)],
                             broker={'right': right, 'commit': 'synthetic:second'})
        assert discounted['status'] == 'issued', discounted.get('reason')
        assert original.Fixture.payload(discounted['data']['checkout_jwt'])['price'] == 4455
        assert counts()[0] == 2 and counts()[4] == 1 and len(signatures) == 2
        after = counts()
        no_issue(execute(second, broker={'right': right, 'commit': 'synthetic:second'}))
        assert counts() == after and len(signatures) == 2 and fixture.sends == 0
        return {'original_checkout': True, 'mock_settlement': True, 'live_calls': 0}
