from contextlib import closing
from dataclasses import dataclass
import hashlib
import hmac
import json
import math
from pathlib import Path
import re
import sqlite3
import sys
import time
from types import ModuleType
import unicodedata

import httpx

ROOT = Path('state/r4-conditional-checkout')
SHOP = 'outseop-r4'
CHAIN_MAX_AGE = 3
SOURCE_PINS = {
    'price_policy': '6e101702c38d47b3f2c68c860dc0198fd1d7557e311c2753dc4a71fed127118f',
    'dispatcher': '84e0eca3a0211e80772ed78f2ba3c166902ba0125577e7153b06cc5bb13de0cd',
    'fixture': '3583926d5154ede9bbc6330103930967b452c04546a19a6078864abfe931b012',
}
HARD = re.compile(r'(?:충족|성립|확인|검증|만족)\s*(?:시(?:에만|에)?|(?:될|할|되는|하는|된|한)\s*(?:때(?:에)?만?|경우(?:에만|에)?))|(?:일|할|될|되는|하는)\s*때\s*만|(?:일|일\s*것인)\s*(?:시에|시)(?=\s|[,.;!?]|$)|경우\s*에\s*만|조건\s*(?:하에|충족을\s*전제로)|전제(?:로|\s*조건)|(?:일|일\s*것에)\s*한해|\b(?:only\s+when|on\s+condition\s+that|subject\s+to|contingent\s+(?:on|upon)|once|assuming|conditional\s+on|when)\b', re.I)
DENIAL_EXTRA = re.compile(r'요청할\s*수\s*있|발급\s*가능(?:한가|한지|할지|할까요)|(?:보낼|받을)\s*수\s*있(?:나요|을까요)|지난\s*(?:일|달|주)|전에\s*(?:요청|부탁)|알아보는\s*중|여부만|조회\s*목적|\b(?:would it be possible|is it possible|may i|was asking|checking only)\b', re.I)


class SourceIntegrity(ValueError):
    pass


def checked_file(path):
    path = path.absolute()
    if (not path.is_relative_to(Path.cwd().resolve()) or '..' in path.parts
            or any(part.is_symlink() for part in (path, *path.parents))
            or path.resolve(strict=True) != path or not path.is_file()):
        raise SourceIntegrity('unexpected source path')
    return path


def pinned_bytes(path, expected):
    raw = checked_file(path).read_bytes()
    if not isinstance(expected, str) or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), expected):
        raise SourceIntegrity('source digest mismatch')
    return raw


def load_sources(sources):
    compiled = [(name, path, compile(raw, str(path), 'exec', dont_inherit=True))
                for name, path, raw in sources]
    previous = {name: sys.modules.get(name) for name, _, _ in compiled}
    loaded = []
    try:
        for name, path, code in compiled:
            module = ModuleType(name)
            module.__file__ = str(path)
            sys.modules[name] = module
            exec(code, module.__dict__)
            if sys.modules.get(name) is not module:
                raise SourceIntegrity('unexpected module replacement')
            loaded.append(module)
    except BaseException:
        for name, module in previous.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
        raise
    return tuple(loaded)


def prior_module(name='logic'):
    directory = Path('tools/.deprecated/conditional_checkout@2').absolute()
    recorded = json.loads(checked_file(directory / 'forge.json').read_bytes())
    if (recorded.get('tool'), recorded.get('version')) != ('conditional_checkout', 2):
        raise SourceIntegrity('verified conditional_checkout v2 is unavailable')
    sources = {file: pinned_bytes(directory / file, recorded['sha256'][file])
               for file in ('logic.py', 'test.py', 'permission.yml')}
    return load_sources([(name, directory / (name + '.py'), sources[name + '.py'])])[0]


def pinned_imports(include_fixture=False, source_dir=Path('codex-r4')):
    names = ('price_policy', 'dispatcher', 'fixture') if include_fixture else ('price_policy', 'dispatcher')
    try:
        sources = []
        for name in names:
            path = (source_dir / (name + '.py')).absolute()
            sources.append((name, path, pinned_bytes(path, SOURCE_PINS[name])))
        modules = load_sources(sources)
        if modules[1].price_policy is not modules[0]:
            raise SourceIntegrity('dispatcher price policy mismatch')
        return modules
    except (OSError, ImportError, SyntaxError) as error:
        raise SourceIntegrity('unable to load verified dependencies') from error


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


def expiry_verified(unit, listing, bank, now):
    return verified_food_expiry(prior_module(), unit, listing, bank, now)


def verified_food_expiry(prior, unit, listing, bank, now):
    if unit.get('kind') != 'food' or listing.get('kind') != 'food':
        return False
    certificate = unit.get('cert')
    if type(certificate) is not dict or set(certificate) != {'cert', 'sig'}:
        return False
    body = certificate['cert']
    if type(body) is not dict or set(body) != {'unit', 'sku', 'shop', 'kind', 'supplied_at', 'expires_at', 'grade'}:
        return False
    quoted, owned, expires = body['supplied_at'], unit.get('supplied_at'), body['expires_at']
    inventory_expiry = unit.get('expires_at')
    timestamps = quoted, owned, now, expires, inventory_expiry
    if (any(type(value) not in (int, float) or (type(value) is float and not math.isfinite(value))
            for value in timestamps)
            or not 0 < quoted <= owned <= now < expires
            or expires != inventory_expiry or type(certificate['sig']) is not str
            or body['unit'] != unit.get('unit') or body['sku'] != unit.get('sku')
            or body['sku'] != listing.get('sku') or body['shop'] != SHOP or body['kind'] != 'food'):
        return False
    try:
        signature = prior.base64.b64decode(certificate['sig'], validate=True)
        return prior.recover(canonical(body), signature) == bank
    except (ValueError, prior.BadSignature):
        return False


def rows_for(prior, core, policy, db, source, now, budget, replay_unit=None):
    _, catalog, chain = source
    bank = prior.chain_terms(core, chain)[3]
    listings = None
    for unit, row in prior.rows_for(core, policy, db, source, now, budget, replay_unit):
        if listings is None:
            listings = {entry['sku']: entry for entry in catalog}
        yield unit, dict(row, food_expiry_verified=verified_food_expiry(prior, unit, listings[unit['sku']], bank, now))


def prepare(prior, core, policy, market, path, root, clock, budget):
    with closing(prior.readonly(path, market.wallet)) as db:
        source = prior.sources(market, budget)
        now = clock()
        available, grouped = {}, {}
        for unit, row in rows_for(prior, core, policy, db, source, now, budget):
            available[unit['unit']] = row
            key = prior.row_key(row)
            previous = grouped.get(key)
            if previous:
                expiries = previous['expires_at'], row['expires_at']
                row = dict(row, min_price_credits=min(previous['min_price_credits'], row['min_price_credits']),
                           expires_at=min(expiries) if None not in expiries else None,
                           food_expiry_verified=previous['food_expiry_verified'] and row['food_expiry_verified'])
            grouped[key] = row
    observed = int(now)
    rows = [grouped[key] for key in sorted(grouped)]
    snapshot = {'shop': SHOP, 'wallet': market.wallet, 'observed_at': observed, 'valid_until': observed + prior.TTL,
                'inventory': source[0], 'catalog': source[1], 'chain': source[2], 'available': available, 'rows': rows}
    budget.check()
    key = prior.save_snapshot(root, snapshot)
    budget.check()
    return {'status': 'prepared', 'snapshot': key, 'observed_at': observed, 'valid_until': observed + prior.TTL,
            'rows': rows, 'payment_request': {'status': 'not_issued'}}


def facts_for(prior, row, now, signed_price=None):
    facts = prior.facts_for(row, now, signed_price)
    facts['public_offer_price_credits'] = row['price_credits']
    return facts


def offer_text(facts):
    return ''.join(f" 현재 공개 제안가 {row['public_offer_price_credits']:,} credits (대기할인·마일리지 적용 전)."
                   for row in facts if 'public_offer_price_credits' in row)


def assent_gate(prior, text, decision, product, positions):
    prior.assent_gate(text, decision, product, positions)
    current = prior.mask(text, [entry.span() for entry in prior.BEFORE.finditer(text)])
    if DENIAL_EXTRA.search(current):
        raise prior.ConditionHold('assent_unclear')
    request = next(prior.REQUEST.finditer(current))
    proven_spans = [position for position in positions if position is not None]
    masked = prior.mask(current, [request.span(), *proven_spans, *([product] if product else [])])
    normalized = ''.join(' ' if unicodedata.category(char) == 'Cf' else char for char in masked)
    for trigger in HARD.finditer(normalized):
        start = max((mark.end() for mark in re.finditer(r'[.!?。！？;\n]', normalized[:trigger.start()])), default=0)
        antecedent = normalized[start:trigger.start()]
        antecedent = prior.TRIGGER.sub(' ', HARD.sub(' ', antecedent))
        if (not any(start <= left and right <= trigger.start() for left, right in proven_spans)
                or prior.RESIDUE.sub('', antecedent)):
            raise prior.ConditionHold('missing_condition')


class SourceRead:
    def __init__(self, market):
        self.market = market
        self.chain_received = None

    def __getattr__(self, name):
        return getattr(self.market, name)

    def get(self, path, **kwargs):
        value = self.market.get(path, **kwargs)
        if path == '/api/chain':
            self.chain_received = time.monotonic()
        return value


@dataclass(frozen=True)
class Check:
    prior: object
    core: object
    policy: object
    market: object
    snapshot: dict
    args: dict
    positions: list
    clock: object
    budget: object

    @property
    def item(self):
        return self.args['decision']['item']

    def rows(self, db, replay_unit=None):
        reader = SourceRead(self.market)
        source = self.prior.sources(reader, self.budget)
        now = self.clock()
        self.prior.check_ttl(self.snapshot, now)
        terms = self.prior.chain_terms(self.core, source[2])
        if terms != self.prior.chain_terms(self.core, self.snapshot['chain']):
            raise self.prior.ConditionHold('chain_changed')
        rows = list(rows_for(self.prior, self.core, self.policy, db, source, now, self.budget, replay_unit))
        return now, rows, (reader.chain_received, terms)

    def product(self, rows):
        return self.prior.product_target(self.args['text'], self.args['decision'], self.args['broker'], rows)

    def report(self, facts):
        return self.prior.report_for(self.args['decision']['conditions'], self.positions, facts)


def read_evidence(check, path):
    with closing(check.prior.readonly(path, check.market.wallet)) as db:
        now, pairs, _ = check.rows(db)
    rows = [row for _, row in pairs]
    item = check.item
    if item is None:
        return check.report({}), []
    try:
        check.product(rows)
    except check.prior.ConditionHold:
        return check.report({}), []
    candidates = [row for row in rows if row['sku'] == item['sku']]
    if not candidates:
        return check.report({}), []
    row = next((row for row in candidates if row['grade'] == item['grade']), candidates[0])
    fact = facts_for(check.prior, row, now)
    return check.report(fact), [fact]


class FilteredMarket:
    def __init__(self, check, db, replay):
        self.check, self.db, self.replay = check, db, replay
        self.real, self.budget, self.snapshot, self.clock = check.market, check.budget, check.snapshot, check.clock
        self.kit = check.prior.SigningProxy(self)
        self.prepared_chain = check.prior.chain_terms(check.core, self.snapshot['chain'])
        self.originals = {unit['unit']: unit for unit in self.snapshot['inventory'] if type(unit) is dict and 'unit' in unit}
        self.checkout_chain = None
        self.checkout_evidence = None
        self.replay_evidence = None

    def __getattr__(self, name):
        return getattr(self.real, name)

    def chain(self):
        self.budget.check()
        prior = self.check.prior
        prior.check_ttl(self.snapshot, self.clock())
        cached, self.checkout_chain = self.checkout_chain, None
        if cached is None or cached[0] is None or not 0 <= time.monotonic() - cached[0] <= CHAIN_MAX_AGE:
            raise prior.ConditionHold('chain_evidence_stale')
        if cached[1] != self.prepared_chain:
            raise prior.ConditionHold('chain_changed')
        return cached[1]

    def inventory(self):
        units, report, facts = self.fresh(self.replay, replay=self.replay is not None, for_checkout=True)
        self.checkout_evidence = report, facts
        if self.replay is not None:
            self.replay_evidence = report, facts
        return units

    def fresh(self, payload=None, replay=False, *, for_checkout=False):
        check, item = self.check, self.check.item
        prior = check.prior
        if payload is not None and (payload.get('shop') != SHOP or payload.get('shop_url') != self.real.shop_url
                or payload.get('item') != item['sku'] or payload.get('claim') != item['grade']
                or not prior.positive(payload.get('price')) or payload['price'] > item['price_credits']
                or not prior.matches(prior.SKU, payload.get('id')) or not prior.matches(prior.SKU, payload.get('unit'))):
            raise prior.ConditionHold('checkout_payload_mismatch')
        now, pairs, chain_evidence = check.rows(self.db, payload['unit'] if replay else None)
        check.product([row for _, row in pairs])
        admitted, facts = [], []
        report = check.report({})
        for unit, row in pairs:
            if row['sku'] != item['sku'] or (payload is not None and unit['unit'] != payload['unit']):
                continue
            observed = facts_for(prior, row, now)
            if not facts:
                facts, report = [observed], check.report(observed)
            original = self.originals.get(unit['unit'])
            prepared = self.snapshot['available'].get(unit['unit'])
            fields = ('sku', 'kind', 'grade', 'cost', 'list_price', 'supplied_at', 'expires_at', 'cert')
            if (not original or not prepared or not prior.compatible(prepared, item) or not prior.compatible(row, item)
                    or prior.row_key(prepared) != prior.row_key(row) or prepared['name'] != row['name']
                    or any(original.get(key) != unit.get(key) for key in fields)):
                continue
            if payload is not None and canonical(payload.get('cert')) != canonical(unit['cert']):
                continue
            if replay:
                issued = check.core.one(self.db, "SELECT id,price,grade FROM sale WHERE unit=? AND status='issued'", unit['unit'])
                if not issued or tuple(issued) != (payload['id'], payload['price'], payload['claim']):
                    continue
            proven = facts_for(prior, row, now, payload['price'] if payload is not None else None)
            checked = check.report(proven)
            if not admitted:
                report, facts = check.report(observed), [observed]
            if prior.passes(checked, unsigned=payload is None):
                admitted.append(unit)
                report, facts = checked, [proven]
                if payload is not None:
                    break
        if not admitted:
            raise prior.ConditionHold('fresh_proof_missing', report, facts)
        self.budget.check()
        if for_checkout:
            self.checkout_chain = chain_evidence
        return admitted, report, facts


def execute(prior, core, policy, market, path, root, clock, budget, args):
    text, decision, broker = (args[key] for key in ('text', 'decision', 'broker'))
    item = decision['item']
    positions = [prior.grounded(text, condition) for condition in decision['conditions']]
    report, facts = prior.report_for(decision['conditions'], positions, {}), []
    try:
        snapshot = prior.load_snapshot(root, args['snapshot'], clock())
        if (snapshot['shop'], snapshot['wallet']) != (SHOP, market.wallet):
            raise prior.ConditionHold('snapshot_identity')
        check = Check(prior, core, policy, market, snapshot, args, positions, clock, budget)
        try:
            if decision['action'] == 'hold':
                raise prior.ConditionHold('model_hold')
            product = check.product(snapshot['rows'])
            assent_gate(prior, text, decision, product, positions)
            if not any(prior.compatible(row, item) for row in snapshot['rows']):
                raise prior.ConditionHold('item_not_prepared')
        except prior.ConditionHold as failure:
            report, facts = read_evidence(check, path)
            raise prior.ConditionHold(failure.reason, report, facts) from failure
        budget.check(3)
        prior.require_ledger(path)
        with closing(core.open_db(path, market.wallet)) as db:
            if not core.reconcile(db, market, clock()):
                raise prior.ConditionHold('reconciliation_pending')
            budget.check(3)
            owner = core.key_of(broker.get('right'))
            existing = core.one(db, "SELECT id,jwt FROM sale WHERE owner=? AND sku=? AND status='issued' ORDER BY created DESC LIMIT 1", owner, item['sku']) if owner else None
            replay = prior.verified_jwt(existing['jwt'], market.wallet) if existing else None
            if existing and (not replay or replay.get('id') != existing['id']):
                raise prior.ConditionHold('checkout_payload_mismatch')
            guard = FilteredMarket(check, db, replay)
            try:
                result = core.checkout(db, guard, item['sku'], broker.get('right'), broker.get('wait'), clock(),
                                       broker.get('observation'), proposed=item['price_credits'],
                                       commit=broker.get('commit'), offer_code=broker.get('offer'))
            except prior.ConditionHold:
                if guard.checkout_evidence is not None:
                    report, facts = guard.checkout_evidence
                raise
            original = result.get('data') or {}
            token = original.get('checkout_jwt')
            if existing and token == existing['jwt'] and guard.replay_evidence is not None:
                report, facts = guard.replay_evidence
            elif guard.kit.signed is not None:
                signed_token, report, facts = guard.kit.signed
                if token != signed_token:
                    raise RuntimeError('pinned issuer returned a different token after signing')
            else:
                if guard.checkout_evidence is not None:
                    report, facts = guard.checkout_evidence
                raise prior.ConditionHold(result.get('outcome') or 'checkout_unavailable')
        payment = {'status': 'issued'}
        data = dict(original, condition_report=report, verified_facts=facts, payment_request=payment)
        reply = result['reply'] + prior.evidence_text(report, facts) + offer_text(facts)
        return dict(core.respond(reply, data), status='issued', condition_report=report, verified_facts=facts, payment_request=payment)
    except prior.ConditionHold as error:
        raise prior.ConditionHold(error.reason, report if error.report is None else error.report,
                                  facts if error.facts is None else error.facts) from error


def held(prior, core, failure):
    result = prior.held(core, failure)
    result['reply'] += offer_text(result['verified_facts'])
    return result


def run(args, kit):
    started = time.monotonic()
    try:
        prior = prior_module()
        policy, core = pinned_imports()
    except (OSError, ValueError, KeyError, ImportError, SyntaxError):
        data = {'status': 'held', 'reason': 'source_integrity', 'condition_report': [],
                'verified_facts': [], 'payment_request': {'status': 'not_issued'}}
        return dict(reply='발급 도구의 소스를 확인할 수 없어 결제서를 발급하지 않았습니다.', state='completed', data=data, **data)
    budget = prior.Budget()
    budget.deadline = started + 12
    try:
        prior.validate(args)
        if kit.testing:
            market = kit.fixture_market(kit)
            path, root = kit.fixture_paths
            clock = kit.fixture_clock
        else:
            market = core.Market(kit)
            path, root, clock = core.DB, ROOT, time.time
        market.deadline = min(market.deadline, budget.deadline)
        budget.check()
        if args['op'] == 'prepare':
            return prepare(prior, core, policy, market, path, root, clock, budget)
        return execute(prior, core, policy, market, path, root, clock, budget, args)
    except prior.ConditionHold as failure:
        return held(prior, core, failure)
    except (OSError, sqlite3.Error, httpx.HTTPError, json.JSONDecodeError):
        return held(prior, core, prior.ConditionHold('market_or_storage_unavailable'))
    except core.Unavailable:
        return held(prior, core, prior.ConditionHold('market_facts_unavailable'))
