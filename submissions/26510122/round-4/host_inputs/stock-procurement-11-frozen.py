"""R4 stock procurement. Development author: OpenAI Codex gpt-6.2-sol.
Inherited procurement, dispatcher, pricing and classification retain their original authorship.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import sys
import time
from types import ModuleType

import httpx

NAME = 'stock_procurement'
DESCRIPTION = 'R4 wholesale coordinator. Actions: context (optional line_cap), plan (plan, decision), execute, reconcile. Authored by OpenAI Codex gpt-6.2-sol, with pinned R4 v8, v9 and primary-match v2 sources. Reviewed liquidity drafts require complete primary-use classifications. The classroom Model selects a basket or holds.'
LIMIT = 100000
WIRE = 2000000
HOST = Path('host_inputs')
ADMISSION = HOST / 'stock-liquidity-admission.json'
POLICY = HOST / 'stock-liquidity-policy.json'
SUMMARY = HOST / 'customer-demand-summary.json'
V9_PINS = {
    'logic.py': 'ef417a1b13d45e336ec4a67d912ee17218a73afb040f20a32615d635fa956cbd',
    'permission.yml': '84227afe08fb722e41725e49adba75c09b301fdc2ecb9146a9d9341d146d55e0',
    'test.py': '0144ef3c161409725c40b042c514501db54294cbea63af5d8cbcb6536668c659',
    'forge.json': 'c26ae477a4c7e69b012a744d0ddb8020e1c23a20deae8dcb2facaeb2470e6a8a',
}
PRIMARY_PINS = {
    'forge.json': '55cf1b0c531e009297372f2329ce49d3410b16bf2f9907cd2c15d14f8531240c',
    'logic.py': '0606c6d50133e9f72df4a7c260f4e1c7ef93a8ec50598e05e7a68dc95adca15d',
    'permission.yml': '1dc66c409c24a86b6bce9b3045899e08bea7635bea43420ebe272d404c08f30d',
    'test.py': 'dbbc3bd1e902701abbfc883f374ac1af7b34c7936514a7f08a6d2442337fd993',
}
V8_SHA = '675bdaa2942f7bdf3d119d10c6e1176f790ae0bacbb22a32cf77ae82de0628c6'
DEPENDENCIES = {
    'price_policy': '6e101702c38d47b3f2c68c860dc0198fd1d7557e311c2753dc4a71fed127118f',
    'dispatcher': '84e0eca3a0211e80772ed78f2ba3c166902ba0125577e7153b06cc5bb13de0cd',
}
FIXTURE_SHA = '3583926d5154ede9bbc6330103930967b452c04546a19a6078864abfe931b012'
POLICY_FIXED = {'schema': 'r4-stock-liquidity-policy.v1', 'merchandise_basket_limit_credits': LIMIT,
                'maximum_requested_skus': 3, 'new_sku_qty': 1, 'holding_horizon_hours': 6,
                'fallback_holding_horizon_hours': 48, 'maximum_wire_credits': WIRE}
DRAFT_EVENT = 'liquidity_draft_policy'
ARM_EVENT = 'liquidity_basket_risk'
IDENTITY = ('sku', 'name', 'category', 'kind', 'list_price')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key')
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError('nonfinite JSON number')


def decode(data):
    return json.loads(data, object_pairs_hook=unique, parse_constant=reject_constant)


def safe_host_bytes(path, limit, mode=None):
    if path.is_absolute() or not path.parts or '..' in path.parts:
        raise ValueError('invalid host path')
    owners = {0, os.geteuid()}
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open('.', flags)
    try:
        for part in path.parts[:-1]:
            child = os.open(part, flags, dir_fd=directory)
            os.close(directory)
            directory = child
            info = os.fstat(directory)
            if info.st_uid not in owners or info.st_mode & 0o022:
                raise ValueError('untrusted host directory')
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, 'rb') as stream:
            before = os.fstat(stream.fileno())
            if (not stat.S_ISREG(before.st_mode) or before.st_uid not in owners or before.st_mode & 0o022
                    or before.st_nlink != 1 or before.st_size > limit
                    or (mode is not None and stat.S_IMODE(before.st_mode) != mode)):
                raise ValueError('untrusted host file')
            data = stream.read(limit + 1)
            after = os.fstat(stream.fileno())
            if (len(data) != before.st_size or len(data) > limit
                    or (before.st_mtime_ns, before.st_ctime_ns) != (after.st_mtime_ns, after.st_ctime_ns)):
                raise ValueError('host file changed while reading')
            return data
    finally:
        os.close(directory)


def host_json(path, limit, mode=None):
    try:
        return decode(safe_host_bytes(path, limit, mode).decode('utf-8'))
    except (OSError, ValueError, RecursionError, AttributeError, NotImplementedError):
        return None


def permission_body(version):
    return ('\n'.join([f'name: {NAME}', 'description: ' + DESCRIPTION, 'permission:',
                       '  network: [market.ourolabs.ai, rpc-testnet.maroo.io]', '  write: [state/r4-benefits]',
                       '  identity: [shop]', '  wallet: [pay]', '  pay_limit: 2000000', '  timeout: 155',
                       'logic: logic.py', 'test: test.py', f'version: {version}',
                       f'replaces: {NAME}@{version-1}']) + '\n').encode()


def profile(directory, read_admission):
    inputs = {name: (directory / name).read_bytes() for name in V9_PINS}
    files = {name: sha(data) for name, data in inputs.items()}
    record = decode(inputs['forge.json'].decode('utf-8'))
    if not isinstance(record, dict):
        raise ValueError('invalid active forge record')
    version = record.get('version')
    if (type(version) is not int or version < 10 or record.get('tool') != NAME or record.get('kit') != 'v5.1'
            or record.get('sha256') != {name: digest for name, digest in files.items() if name != 'forge.json'}):
        raise ValueError('unexpected active forge record')
    body = permission_body(version)
    if inputs['permission.yml'] not in (body, body.replace(b'\n', b'\r\n')):
        raise ValueError('unexpected active tool permissions')
    approved = read_admission()
    return (isinstance(approved, dict) and type(approved.get('version')) is int and approved == {
        'schema': 'r4-stock-liquidity-admission.v1', 'tool': NAME, 'version': version, 'files': files})


def source(path, digest):
    data = path.read_bytes()
    if sha(data) != digest:
        raise ValueError('pinned source digest mismatch: ' + path.name)
    return data


def verified_files(directory, pins):
    return {name: source(directory / name, digest) for name, digest in pins.items()}


def v9_files(directory):
    archived = directory.parent / '.deprecated' / (NAME + '@9')
    current = directory.parent / NAME
    selected = archived if os.path.lexists(archived) else current
    return selected, verified_files(selected, V9_PINS)


def namespace(data, path, name):
    result = {'__name__': name, '__file__': str(path.absolute())}
    exec(compile(data, result['__file__'], 'exec'), result)
    return result


def ancestors(directory):
    v9_path, v9 = v9_files(directory)
    v8_path = HOST / 'legacy-stock8.py'
    v8_code = source(v8_path, V8_SHA)
    dependencies = []
    for name, digest in DEPENDENCIES.items():
        path = Path('codex-r4') / (name + '.py')
        dependencies.append((name, path, source(path, digest)))
    previous = {name: sys.modules.get(name) for name, _, _ in dependencies}
    try:
        for name, path, code in dependencies:
            module = ModuleType(name)
            module.__file__ = str(path.absolute())
            sys.modules[name] = module
            exec(compile(code, module.__file__, 'exec'), module.__dict__)
        old = namespace(v8_code, v8_path, 'logic')
    finally:
        for name, module in previous.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
    return old, namespace(v9['logic.py'], v9_path / 'logic.py', 'stock9')


def primary_source(directory):
    path = directory.parent / 'stock_primary_matches'
    files = verified_files(path, PRIMARY_PINS)
    return namespace(files['logic.py'], path / 'logic.py', 'stock_primary_matches_v2')


def operating_policy(raw, now):
    if not isinstance(raw, dict) or set(raw) != POLICY_FIXED.keys() | {'policy_id', 'starts_at', 'ends_at'}:
        return None
    if any(type(raw[key]) is not type(value) or raw[key] != value for key, value in POLICY_FIXED.items()):
        return None
    ident, start, end = (raw[key] for key in ('policy_id', 'starts_at', 'ends_at'))
    if (type(ident) is str and re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,47}', ident)
            and type(start) is int and type(end) is int and 0 <= start <= now < end <= 10**11
            and 0 < end - start <= 86400):
        return {'policy_id': ident, 'starts_at': start, 'ends_at': end}
    return None


def health(raw, now, prior):
    if not isinstance(raw, dict):
        return None
    observed, until = raw.get('observed_at'), raw.get('valid_until')
    if not (prior['_number'](observed) and prior['_number'](until)
            and 0 <= observed <= now < until <= observed + 150 and now - observed <= 120):
        return None
    return raw['trial_terms'] if isinstance(prior['_queries'](raw, now), list) else None


class Stock:
    def __init__(self, old, prior, primary, admitted, read_policy, read_summary):
        self.old = old
        self.prior = prior
        self.primary = primary
        self.sales = old['sales']
        self.admitted = admitted
        self.read_policy = read_policy
        self.read_summary = read_summary
        self.native_candidates = old['candidates']
        self.legacy_candidates = prior['_prioritize'](self.native_candidates, read_summary)

    def terms(self, now):
        if not self.admitted:
            return None, None
        policy = operating_policy(self.read_policy(), now)
        if policy is None:
            return None, None
        terms = health(self.read_summary(), now, self.prior)
        return (policy, terms) if terms is not None else (None, None)

    def carry(self, goods, inv, hours=6):
        rate = inv.get('storage_per_day')
        if type(rate) not in (int, float) or not math.isfinite(rate) or not 0 <= rate <= 1:
            raise self.sales.Unavailable('unknown storage rate')
        return math.ceil(goods * rate * hours / 24)

    def balances(self, db, inv, now, chain, exclude=None):
        original = self.old['capacity'](db, inv, now, chain, exclude=exclude)
        goods = sum(unit['cost'] for unit in self.old['quality'](inv, now) if unit.get('kind') == 'goods')
        storage = self.sales.whole(inv.get('storage_due_with_next_lot'))
        forum_bound = self.sales.whole(inv.get('next_dislike_fee'))
        fixed = original['cash_reserve'] - original['holding_and_dues']
        return original, goods, storage, forum_bound, fixed

    def draft_finance(self, db, inv, now, chain):
        base, goods, storage, forum_bound, fixed = self.balances(db, inv, now, chain)
        forward = self.carry(goods, inv)
        reserve = fixed + storage + forum_bound + forward
        pending = base['pending_cost']
        equity = max(0, base['equity_at_cost'] - storage - forum_bound - pending)
        maximum = equity * 80 // 100
        spend = max(0, min(LIMIT, base['cash'] - reserve - pending, maximum - base['stock_cost'] - pending))
        return dict(base, cash_reserve=reserve, holding_and_dues=storage + forum_bound + forward,
                    inventory_target=equity * 65 // 100, inventory_maximum=maximum, spend_room=spend)

    def request_index(self, terms):
        words = self.prior['_words']
        safe = self.primary['safe_text']
        return [(term['canonical'], tuple(words(query) for query in term['queries']))
                for term in terms if safe(term['canonical'], 100)]

    def requested_terms(self, item, indexed):
        safe = self.primary['safe_text']
        name, category = item.get('name'), item.get('category')
        if not safe(name, 512) or not safe(category, 512):
            return []
        words = self.prior['_words']
        tokens = words(name) | words(category)
        return sorted({canonical for canonical, queries in indexed if any(query and query <= tokens for query in queries)})[:3]

    def requested(self, db, inv, catalog, chain, finance, now, terms):
        if not terms or finance['spend_room'] <= finance['acquisition_buffer']:
            return []
        old, sales = self.old, self.sales
        indexed = self.request_index(terms)
        own = old['quality'](inv, now)
        occupied = {unit['sku'] for unit in own}
        categories = old['Counter'](unit.get('category') for unit in own)
        for order in old['pending'](db):
            occupied.add(order['sku'])
            categories[catalog.get(order['sku'], {}).get('category')] += order['qty']
        surge = {row.get('sku'): row.get('factor') for row in inv.get('surge', []) if isinstance(row, dict)}
        choices = []
        for sku, item in catalog.items():
            kind, category = item.get('kind'), item.get('category')
            if sku in occupied or kind not in ('goods', 'food') or not isinstance(category, str):
                continue
            cat_room = max(0, old['PER_CATEGORY'] - categories[category])
            factor = surge.get(sku, 1)
            if not cat_room or type(factor) not in (int, float) or not math.isfinite(factor) or not 1 <= factor <= 10:
                continue
            requested = self.requested_terms(item, indexed)
            if not requested:
                continue
            try:
                cost = old['candidate_cost'](item, factor)
            except sales.Unavailable:
                continue
            carry = self.carry(cost, inv) if kind == 'goods' else 0
            if cost > old['WALLET_MAX_CREDITS'] or cost + carry + finance['acquisition_buffer'] > finance['spend_room']:
                continue
            margin = old['expected_contribution'](item, factor, chain, inv)
            if max(margin['by_grade'].values()) <= 0:
                continue
            option = {'scenario': 'requested_trial', 'horizon_hours': None, 'target': 1,
                      'qty': 1, 'estimated_ceiling': cost}
            choices.append({'sku': sku, 'name': item['name'], 'kind': kind, 'category': category,
                            'tier': 'requested_trial', 'list_price': item['list_price'], 'stock': 0, 'pending': 0,
                            'unit_ceiling': cost, 'category_room': cat_room, 'options': [option],
                            'demand': {'rate': None, 'positive_sales_12h': 0, 'windows': {}},
                            'margin_scenario': margin, 'requested_terms': requested})
        return old['diverse_novel'](choices, now)[:24]

    def tag(self, db, ident):
        row = self.sales.one(db, 'SELECT summary FROM stock_audit WHERE event=? AND reference=?', DRAFT_EVENT, ident)
        return decode(row['summary']) if row else None

    def classified(self, row, tag, settings, now):
        lexical = settings.get('lexical_choices')
        if type(lexical) is not list:
            return None
        if not lexical:
            return [] if tag.get('scope') is None else None
        prepared = self.primary['build_scope'](row['id'], row['expires'], lexical, now)
        if prepared.get('status') != 'prepared' or prepared['scope'] != tag.get('scope'):
            return None
        primary = self.primary['cached_primary'](prepared, self.primary['read_cache'](), now)
        if primary is None:
            return None
        return [choice for pair, choice in zip(prepared['pairs'], lexical) if pair['id'] in primary]

    def visible(self, row, tag, policy, now):
        if tag is None:
            return {'status': 'draft_not_liquidity_scoped'}
        if tag['policy'] != policy:
            return {'status': 'liquidity_policy_unavailable'}
        settings = decode(row['choices'])
        primary = self.classified(row, tag, settings, now)
        if primary is None:
            return {'status': 'matching_pending'}
        finance = settings['finance']
        limits = settings['limits']
        basket_rows = []
        for choice in primary:
            option = choice['options'][0]
            adjusted = dict(option, estimated_ceiling=option['estimated_ceiling'] + tag['carries'][choice['sku']])
            basket_rows.append(dict(choice, options=[adjusted]))
        baskets = self.old['alternatives'](basket_rows, finance['spend_room'], settings['novel_limit'],
                                          limits['lines'], finance['acquisition_buffer'])
        ceilings = {choice['sku']: choice['options'][0]['estimated_ceiling'] for choice in primary}
        for basket in baskets:
            basket['estimated_goods'] = sum(ceilings[line['sku']] for line in basket['lines'])
        public = {key: value for key, value in settings.items() if key != 'lexical_choices'}
        return {'status': 'draft', 'plan': row['id'], 'context': dict(public, choices=primary, alternatives=baskets)}

    def context(self, db, market, now, line_cap):
        old, sales = self.old, self.sales
        policy, terms = self.terms(now)
        if policy is None:
            old['candidates'] = self.legacy_candidates
            try:
                result = old['stock_context'](db, market, now, line_cap)
            finally:
                old['candidates'] = self.native_candidates
            if result.get('status') == 'draft' and self.tag(db, result['plan']) is not None:
                return {'status': 'liquidity_policy_unavailable'}
            return result
        line_cap = min(3, sales.whole(line_cap, 1, old['WINDOW_LINES']))
        inv, chain = market.snapshot(), market.chain()
        key, opens, closes = old['window'](inv)
        with sales.atomic(db):
            old['observe'](db, old['quality'](inv, now), now)
        finance = self.draft_finance(db, inv, now, chain)
        bounds = {'opens_at': opens, 'closes_at': closes}
        if not opens - old['PREPARE_LEAD'] <= now < closes - old['END_BUFFER']:
            return dict(bounds, status='waiting', finance=finance)
        existing = sales.one(db, 'SELECT * FROM stock_plan WHERE window=?', key)
        if existing and existing['status'] != 'draft':
            return dict(bounds, status=existing['status'])
        if existing and now < existing['expires']:
            return self.visible(existing, self.tag(db, existing['id']), policy, now)
        expiry = min(now + old['APPROVAL_TTL'], closes - old['END_BUFFER'], policy['ends_at'])
        ident = secrets.token_hex(16)
        rows = self.requested(db, inv, market.catalog(), chain, finance, now, terms)
        scope = self.primary['build_scope'](ident, expiry, rows, now).get('scope')
        if rows and not scope:
            if math.floor(expiry) <= now:
                return dict(bounds, status='waiting', finance=finance)
            raise sales.Unavailable('invalid lexical draft identity')
        carries = {row['sku']: self.carry(row['options'][0]['estimated_ceiling'], inv) if row['kind'] == 'goods' else 0
                   for row in rows}
        settings = dict(bounds, finance=finance, novel_limit=line_cap,
                        limits={'lines': line_cap, 'per_sku': old['PER_SKU'], 'per_category': old['PER_CATEGORY']},
                        choices=[], alternatives=[], lexical_choices=rows,
                        cold_start='Customer inquiries are weak interest. Each choice is a one-unit trial.',
                        exposure_note='Measured from actual available R4 stock. Missing observations are unknown.')
        with sales.atomic(db):
            db.execute('''INSERT INTO stock_plan VALUES(?,?,?,?,?,?,?,?,NULL,'draft')
                          ON CONFLICT(window) DO UPDATE SET id=excluded.id,scope=excluded.scope,planned=excluded.planned,
                          expires=excluded.expires,choices=excluded.choices WHERE stock_plan.status='draft'
                          AND stock_plan.expires<=?''',
                       (key, ident, market.wallet, now, expiry, opens, closes, old['entries'](settings), now))
            row = sales.one(db, 'SELECT * FROM stock_plan WHERE window=?', key)
            if row['id'] == ident:
                old['log'](db, now, 'prepared_candidates', ident, choices=len(rows), opens=opens, closes=closes)
                old['log'](db, now, DRAFT_EVENT, ident, policy=policy, carries=carries, scope=scope)
        if row['status'] != 'draft':
            return dict(bounds, status=row['status'])
        return self.visible(row, self.tag(db, row['id']), policy, now)

    def matching_identity(self, choice, item, indexed):
        if any(type(item.get(key)) is not type(choice[key]) or item[key] != choice[key] for key in IDENTITY):
            return False
        return self.requested_terms(item, indexed) == choice['requested_terms']

    def plan(self, db, market, now, ident, decision):
        old, sales = self.old, self.sales
        if not isinstance(decision, dict) or decision.get('action') != 'buy':
            return old['stock_plan'](db, market, now, ident, decision)
        row = sales.one(db, 'SELECT * FROM stock_plan WHERE id=?', ident)
        if not row or row['scope'] != market.wallet or row['status'] != 'draft' or row['expires'] <= now:
            return {'status': 'invalid_plan'}
        tag = self.tag(db, ident)
        policy, _ = self.terms(now)
        if tag is None:
            if policy is not None:
                return {'status': 'draft_not_liquidity_scoped'}
            return old['stock_plan'](db, market, now, ident, decision)
        if policy is None or policy != tag['policy']:
            return {'status': 'liquidity_policy_unavailable'}
        settings = decode(row['choices'])
        lines = decision.get('lines')
        if (set(decision) - {'action', 'lines', 'reason'} or not isinstance(lines, list)
                or not 1 <= len(lines) <= min(3, settings['limits']['lines'])):
            return {'status': 'invalid_choice'}
        seen = set()
        for line in lines:
            if (not isinstance(line, dict) or line.keys() != {'sku', 'qty'} or type(line['sku']) is not str
                    or line['sku'] in seen or type(line['qty']) is not int or line['qty'] != 1):
                return {'status': 'invalid_choice'}
            seen.add(line['sku'])
        catalog = market.catalog()
        with sales.atomic(db):
            now = max(now, time.time())
            current = sales.one(db, 'SELECT * FROM stock_plan WHERE id=?', ident)
            if not current or current['status'] != 'draft' or current['scope'] != market.wallet or current['expires'] <= now:
                return {'status': 'invalid_plan'}
            tag = self.tag(db, ident)
            policy, terms = self.terms(now)
            if not tag or policy is None or policy != tag['policy']:
                return {'status': 'liquidity_policy_unavailable'}
            settings = decode(current['choices'])
            primary = self.classified(current, tag, settings, now)
            if primary is None:
                return {'status': 'matching_pending'}
            choices = {choice['sku']: choice for choice in primary}
            indexed = self.request_index(terms)
            selected, categories = [], old['Counter']()
            risk = ceiling = 0
            for line in lines:
                sku = line['sku']
                choice = choices.get(sku)
                if choice is None or not self.matching_identity(choice, catalog.get(sku, {}), indexed):
                    return {'status': 'requested_match_unavailable'}
                option = choice['options'][0]
                categories[choice['category']] += 1
                if categories[choice['category']] > choice['category_room']:
                    return {'status': 'category_limit'}
                cost = option['estimated_ceiling']
                ceiling += cost
                risk += cost + tag['carries'][sku] + settings['finance']['acquisition_buffer']
                selected.append(dict(sku=sku, qty=1, scenario=option['scenario'], target=option['target'],
                                     goods_ceiling=cost, tier=choice['tier'], coverage_hours=option['horizon_hours'],
                                     list_price=choice['list_price'], kind=choice['kind'], category=choice['category']))
            if risk > min(LIMIT, settings['finance']['spend_room']):
                return {'status': 'basket_exceeds_limit'}
            reason = decision.get('reason')
            reason_status = 'complete' if isinstance(reason, str) and 1 <= len(reason.strip()) <= 160 else 'incomplete'
            if reason_status == 'incomplete':
                reason = 'Model selection recorded without a usable explanation'
            db.execute("UPDATE stock_plan SET status='ready',decision=? WHERE id=?",
                       (old['entries']({'lines': selected, 'reason': reason}), ident))
            old['log'](db, now, 'model_approved', ident, choice=selected, reason=reason,
                       reason_status=reason_status, goods_ceiling=ceiling)
        return {'status': 'ready', 'lines': len(selected)}

    def chosen_current(self, plan, tag, line, catalog, now):
        policy, terms = self.terms(now)
        if policy is None or policy != tag['policy'] or type(tag.get('scope')) is not str:
            return False
        primary = self.classified(plan, tag, decode(plan['choices']), now)
        if primary is None:
            return False
        choice = next((item for item in primary if item['sku'] == line['sku']), None)
        return (choice is not None and line['tier'] == choice['tier'] and line['qty'] == 1
                and all(line[key] == choice[key] for key in ('list_price', 'kind', 'category'))
                and line['goods_ceiling'] == choice['options'][0]['estimated_ceiling']
                and self.matching_identity(choice, catalog.get(line['sku'], {}), self.request_index(terms)))

    def stock_fits(self, db, inv, catalog, line, now, exclude=None, enhanced=False):
        units = self.old['quality'](inv, now)
        pending = [row for row in self.old['pending'](db) if row['id'] != exclude]
        sku, category, qty = line['sku'], line['category'], line['qty']
        projected = sum(unit['sku'] == sku for unit in units) + sum(row['qty'] for row in pending if row['sku'] == sku)
        category_count = sum(unit.get('category') == category for unit in units)
        category_count += sum(row['qty'] for row in pending if catalog.get(row['sku'], {}).get('category') == category)
        return (not enhanced or projected == 0) and projected + qty <= line['target'] and category_count + qty <= self.old['PER_CATEGORY']

    def spent(self, db, plan_id, exclude):
        used = 0
        rows = db.execute('''SELECT id FROM stock_intent WHERE plan_id=? AND id!=?
                             AND state!='no_purchase' ''', (plan_id, exclude)).fetchall()
        for row in rows:
            audits = db.execute('SELECT summary FROM stock_audit WHERE event=? AND reference=?', (ARM_EVENT, row['id'])).fetchall()
            if len(audits) != 1:
                raise self.sales.Unavailable('basket risk evidence unavailable')
            used += self.sales.whole(decode(audits[0]['summary'])['risk'], 1, LIMIT)
        return used

    def liquidity_quote(self, db, quote, line, inv, chain, now, plan_id, intent):
        old, sales = self.old, self.sales
        credit, bps, network, recipient = chain
        base, goods, debt, forum_bound, fixed = self.balances(db, inv, now, chain, exclude=intent)
        if not isinstance(quote, dict) or type(quote.get('quote')) is not str or not re.fullmatch(r'q-[0-9a-f]{16}', quote['quote']):
            raise sales.Unavailable('invalid quote ID')
        gross = sales.whole(quote.get('goods'), 1, min(LIMIT, old['WALLET_MAX_CREDITS'], line['goods_ceiling']))
        storage = sales.whole(quote.get('storage'))
        forum = sales.whole(quote.get('forum_fees'))
        total = sales.whole(quote.get('total'), 1, WIRE)
        gas = base['acquisition_buffer']
        if (storage != debt or forum > forum_bound or total != gross + storage + forum or total + gas > WIRE
                or sales.whole(quote.get('expires_in'), 1, 3600) < old['END_BUFFER']):
            raise sales.Unavailable('wholesale obligations or expiry do not match')
        marker = '0x' + sha(quote['quote'].encode())
        pay = quote.get('pay')
        if (not isinstance(pay, dict) or sales.address(pay.get('to')) != recipient
                or pay.get('wei') != str(total * credit) or pay.get('data') != marker):
            raise sales.Unavailable('invalid wholesale payment instructions')
        units = quote.get('units')
        if (line['tier'] != 'requested_trial' or line['qty'] != 1 or not isinstance(units, list) or len(units) != 1):
            raise sales.Unavailable('wrong trial quantity')
        unit = units[0]
        if (not isinstance(unit, dict) or unit.get('sku') != line['sku'] or unit.get('kind') != line['kind']
                or type(unit.get('list_price')) is not int or unit['list_price'] != line['list_price']
                or unit.get('category') != line['category'] or type(unit.get('unit')) is not str
                or not re.fullmatch(r'u-[0-9a-f]{12}', unit['unit']) or unit.get('grade') not in sales.GRADES
                or sales.whole(unit.get('cost'), 1) != gross):
            raise sales.Unavailable('invalid quoted unit')
        if any(existing['unit'] == unit['unit'] for existing in old['quality'](inv, now)):
            raise sales.Unavailable('quoted unit already in inventory')
        if line['kind'] == 'food':
            if sales.number(unit.get('expires_at')) - now < old['FOOD_TRIAL_MIN_HOURS'] * old['HOUR'] + old['FOOD_HANDLING_BUFFER']:
                raise sales.Unavailable('insufficient food life')
        elif line['kind'] != 'goods' or unit.get('expires_at') is not None:
            raise sales.Unavailable('invalid goods expiry')
        added_goods = gross if line['kind'] == 'goods' else 0
        retail = unit['list_price'] * sales.GRADES[unit['grade']] // 100
        discounted = retail - 2 * (retail // 100)
        proceeds = discounted - discounted * bps // 10000 - network // 2
        new_storage = self.carry(added_goods, inv, 24)
        if proceeds <= gross + forum + gas + new_storage + math.ceil(retail * old['REFUND_STRESS']):
            raise sales.Unavailable('inadequate incremental margin')
        carry = self.carry(goods + added_goods, inv)
        risk = gross + forum + gas + max(0, carry - self.carry(goods, inv))
        if self.spent(db, plan_id, intent) + risk > LIMIT:
            raise sales.Unavailable('approved basket risk exceeded')
        remaining_cash = base['cash'] - total - gas
        post_stock = base['stock_cost'] + gross
        unpaid_storage = debt - storage
        if (remaining_cash < fixed + base['pending_cost'] + unpaid_storage + carry
                or 5 * post_stock > 4 * (remaining_cash + post_stock)):
            raise sales.Unavailable('post-payment reserve or exposure exceeded')
        return {'quote': quote['quote'], 'total': total, 'marker': marker, 'recipient': recipient,
                'wei': str(total * credit), 'units': [unit['unit']], 'risk': risk}

    def execute(self, db, market, now, pay):
        old, sales = self.old, self.sales
        started = time.monotonic()

        def clock():
            return max(time.time(), now + time.monotonic() - started)

        inv = market.snapshot()
        key, opens, closes = old['window'](inv)
        end_buffer = old['END_BUFFER']
        if not opens <= now < closes - end_buffer or (inv.get('restock') or {}).get('open') is not True:
            return {'status': 'window_closed'}
        chain, catalog = market.chain(), market.catalog()
        with sales.atomic(db):
            if sales.one(db, "SELECT sale_id FROM refund WHERE status IN ('sending','pending_unknown')"):
                return {'status': 'unresolved_refund_payment'}
            if old['pending'](db):
                return {'status': 'unresolved_prior_payment'}
            if sales.one(db, 'SELECT id FROM stock_intent WHERE created>? LIMIT 1', now - 10):
                return {'status': 'supply_gap'}
            plan = sales.one(db, "SELECT * FROM stock_plan WHERE window=? AND status='ready'", key)
            if not plan or plan['expires'] <= now or plan['scope'] != market.wallet:
                return {'status': 'no_approved_open_plan'}
            tag = self.tag(db, plan['id'])
            if tag is not None and self.terms(clock())[0] != tag['policy']:
                return {'status': 'liquidity_policy_unavailable'}
            for line in decode(plan['decision'])['lines']:
                if not sales.one(db, 'SELECT id FROM stock_intent WHERE plan_id=? AND sku=?', plan['id'], line['sku']):
                    break
            else:
                db.execute("UPDATE stock_plan SET status='attempted' WHERE id=?", (plan['id'],))
                return {'status': 'attempted'}
            item = catalog.get(line['sku'], {})
            if (item.get('list_price'), item.get('kind'), item.get('category')) != (line['list_price'], line['kind'], line['category']):
                return {'status': 'catalog_changed'}
            if tag is not None and not self.chosen_current(plan, tag, line, catalog, clock()):
                return {'status': 'requested_match_unavailable'}
            if not self.stock_fits(db, inv, catalog, line, now, enhanced=tag is not None):
                return {'status': 'fresh_quantity_limit'}
            limits = self.draft_finance(db, inv, now, chain) if tag is not None else old['capacity'](db, inv, now, chain)
            if limits['spend_room'] < line['goods_ceiling'] + limits['acquisition_buffer']:
                return {'status': 'fresh_cash_limit'}
            intent = secrets.token_hex(16)
            db.execute('''INSERT INTO stock_intent(id,plan_id,sku,qty,total,state,created)
                          VALUES(?,?,?,?,?,'reserved',?)''', (intent, plan['id'], line['sku'], line['qty'], line['goods_ceiling'], now))
            old['log'](db, now, 'wholesale_intent_reserved', intent, sku=line['sku'], qty=line['qty'])

        def decline(reason):
            return old['no_purchase'](db, intent, clock(), reason)

        try:
            quote_started = time.monotonic()
            status, raw = market.supply({'sku': line['sku'], 'qty': line['qty']})
            if status != 402:
                return decline('non_quote_response_no_payment')
            received = time.monotonic()
            if market.chain() != chain:
                return decline('bank_terms_changed_before_payment')
            chain_before = sales.hex_int(market.rpc('eth_blockNumber'))
            ledger_before = old['ledger_tail'](market)
            if tag is not None:
                catalog = market.catalog()
            snapshot_started = time.monotonic()
            after = market.snapshot()
            fresh_window, _, fresh_closes = old['window'](after)
            if fresh_window != key or (after.get('restock') or {}).get('open') is not True:
                return decline('window_changed_before_payment')
            expiry_start = quote_started if tag is not None else received
            with sales.atomic(db):
                current = clock()
                held = sales.one(db, 'SELECT state FROM stock_intent WHERE id=?', intent)
                if not held or held['state'] != 'reserved':
                    return {'status': 'prepayment_reservation_no_longer_current'}
                expiry = sales.whole(raw.get('expires_in'), 1, 3600)
                if (current >= min(fresh_closes - end_buffer, plan['expires'])
                        or time.monotonic() - expiry_start >= expiry - end_buffer
                        or (tag is not None and (time.monotonic() - snapshot_started > 10
                            or not self.chosen_current(plan, tag, line, catalog, current)))
                        or any(row['id'] != intent for row in old['pending'](db))
                        or sales.one(db, "SELECT sale_id FROM refund WHERE status IN ('sending','pending_unknown')")
                        or not self.stock_fits(db, after, catalog, line, current, intent, tag is not None)):
                    raise sales.Unavailable('prepayment recheck failed')
                if tag is not None:
                    quo = self.liquidity_quote(db, raw, line, after, chain, current, plan['id'], intent)
                else:
                    room = old['capacity'](db, after, current, chain, exclude=intent)['spend_room']
                    quo = old['validate_quote'](raw, line, market, after, chain, current, room)
                if sales.one(db, 'SELECT id FROM stock_intent WHERE quote=?', quo['quote']):
                    raise sales.Unavailable('duplicate quote')
                changed = db.execute('''UPDATE stock_intent SET state='sending',quote=?,total=?,marker=?,recipient=?,wei=?,
                                        units=?,chain_anchor=?,ledger_anchor=? WHERE id=? AND state='reserved' ''',
                                     (quo['quote'], quo['total'], quo['marker'], quo['recipient'], quo['wei'],
                                      old['entries'](quo['units']), chain_before, ledger_before, intent))
                if changed.rowcount != 1:
                    return {'status': 'prepayment_reservation_no_longer_current'}
                if tag is not None:
                    old['log'](db, current, ARM_EVENT, intent, risk=quo['risk'])
                old['log'](db, current, 'wallet_send_started', intent, total=quo['total'])
        except (httpx.HTTPError, sales.Unavailable, OSError, ValueError, TypeError, KeyError, AttributeError):
            return decline('invalid_or_unavailable_quote_no_payment')
        if tag is not None:
            try:
                checked = self.chosen_current(plan, tag, line, catalog, clock())
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                checked = False
            if (not checked or clock() >= min(fresh_closes - end_buffer, plan['expires'])
                    or time.monotonic() - snapshot_started > 10 or time.monotonic() - expiry_start >= expiry - end_buffer):
                return {'status': 'payment_held_after_arming'}
        try:
            tx = sales.tx_hash(pay(quo['recipient'], int(quo['wei']), quo['marker']))
        except Exception:
            tx = None
        with sales.atomic(db):
            db.execute("UPDATE stock_intent SET tx=?,state=?,retry_at=? WHERE id=? AND state='sending'",
                       (tx, 'paid' if tx else 'unknown', now, intent))
            old['log'](db, now, 'wallet_result', intent, verified_hash=bool(tx))
        return {'status': 'paid_pending_confirmation' if tx else 'payment_unknown'}


def run(args, kit):
    directory = Path(__file__).absolute().parent
    try:
        admitted = profile(directory, lambda: host_json(ADMISSION, 8192, 0o400))
        old, prior = ancestors(directory)
        primary = primary_source(directory) if admitted else None
    except (OSError, ValueError, ImportError, RuntimeError, RecursionError):
        return {'status': 'authoritative_check_unavailable'}
    stock = Stock(old, prior, primary, admitted, lambda: host_json(POLICY, 8192), lambda: host_json(SUMMARY, 131072))
    sales = stock.sales
    db = None
    try:
        market = old['Market'](kit)
        db = old['ledger'](market.wallet)
        now = time.time()
        action = args.get('action')
        if action == 'context':
            return stock.context(db, market, now, args.get('line_cap', old['WINDOW_LINES']))
        if action == 'plan':
            return stock.plan(db, market, now, args['plan'], args['decision'])
        if action == 'execute':
            from eth_utils import to_checksum_address
            return stock.execute(db, market, now,
                                 lambda to, wei, marker: kit.pay(to_checksum_address(to), wei, marker, role='shop'))
        if action == 'reconcile':
            return old['stock_reconcile'](db, market, now)
        return {'status': 'invalid_action'}
    except (sales.Unavailable, sqlite3.Error, httpx.HTTPError, OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return {'status': 'authoritative_check_unavailable'}
    finally:
        if db is not None:
            db.close()
