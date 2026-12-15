"""Owned-runtime signing guard for the owner-approved recurring procurement mandate (recurring-procurement-100-v1).

Same contract as demand_pilot_guard (official kit.pay -> Signer.do -> maroo.pay; the shop wallet given to maroo.pay is
a scoped proxy that admits the exact payload against a persisted immutable budget before the key signs), with its own
separate authority and ledger: ADDITIONAL all-in lifetime 100 tOKRW (value + gas limit x max fee, padded upper bound,
never released, never replenished by resale), one unit per purchase, at most one admission per 30-minute review
window, the three initially approved SKUs only, and repeated cycles of the same SKU only after the previous cycle's
payment is confirmed AND the parent-supplied settlement check proves that unit sold/settled. No new admission while
any earlier intent lacks a confirmed receipt. The old 20/50 ledgers are never opened by this module.

What this guard does NOT do: it does not verify supplier honesty, stock, sale price or margin. Those are separate
native-executor preconditions; the guard only consumes the executor's durable, immutable per-cycle pre-intent file
(PREINTENT_DIR/restock_intent_<SKU>.c<seq>.json, written once, never rewritten) and binds the signed payload to it.
The route is selected by the capability's server-side tool identity and the logic.py hash recorded at grant time,
never by request JSON.
"""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import os
import re
import secrets
import sqlite3
import time

from eth_account import Account
from eth_utils import keccak

from gas_budget_guard import CHAIN_ID, GuardRejected, GuardUnavailable, normalize


@dataclass(frozen=True)
class RecurringConfig:
    mandate_id: str
    tool: str
    role: str
    cap_wei: int
    db_name: str
    eligible_skus: tuple
    review_seconds: int
    max_units_per_purchase: int
    max_purchases_per_review: int
    quote_ttl: int
    credit_wei: int


CONFIG = RecurringConfig('recurring-procurement-100-v1', 'safe_restock_100', 'shop', 100 * 10**18,
                         'recurring_trade_100_v1.sqlite3', ('Ge7c7a1f6', 'Gee21123c', 'Gfb75cab6'), 30 * 60, 1, 1,
                         120, 10**15)
MANDATE_ID, TOOL, ROLE, CAP_WEI, DB_NAME = CONFIG.mandate_id, CONFIG.tool, CONFIG.role, CONFIG.cap_wei, CONFIG.db_name
ELIGIBLE_SKUS_ORDERED = CONFIG.eligible_skus
ELIGIBLE_SKUS = frozenset(CONFIG.eligible_skus)
REVIEW_SECONDS, QUOTE_TTL, CREDIT_WEI = CONFIG.review_seconds, CONFIG.quote_ttl, CONFIG.credit_wei
PREINTENT_DIR = 'restock_records'                 # executor permission.write = [restock_records]
PREINTENT_SCHEMA = 'restock-preintent-v1'
PREINTENT_KEYS = frozenset({'schema', 'mandate_id', 'cycle_id', 'sku', 'cycle_seq', 'units', 'quote_id', 'credits',
                            'wei', 'to', 'data', 'quote_requested_at', 'quote_expires_at', 'prior_settlement'})
LOCK_TIMEOUT = 2.0
SKU_RE = re.compile(r'[A-Za-z0-9_-]{1,64}')
ADDRESS = re.compile(r'0x[0-9a-fA-F]{40}')
HEXDATA = re.compile(r'0x([0-9a-fA-F]{2})*')
SHA = re.compile(r'[0-9a-f]{64}')
SCOPE = json.dumps(dict(mandate=MANDATE_ID, tool=TOOL, role=ROLE, chain_id=CHAIN_ID, cap_wei=str(CAP_WEI),
                        eligible_skus=list(CONFIG.eligible_skus), review_seconds=REVIEW_SECONDS, max_units=1,
                        max_per_review=1, credit_wei=str(CREDIT_WEI), db_name=DB_NAME),
                   sort_keys=True, separators=(',', ':'))

COLUMNS = ('id', 'cycle_id', 'sku', 'cycle_seq', 'quote_id', 'review_slot', 'prior_settlement', 'preintent_sha256',
           'credits', 'address', 'chain_id', 'nonce', 'to_addr', 'value', 'gas', 'fee_kind', 'max_fee',
           'priority_fee', 'data_hex', 'total_wei', 'preimage', 'preimage_sha256', 'tool_sha256', 'status',
           'signed_hash', 'created', 'signed_at')
_FROZEN = [c for c in COLUMNS if c not in ('status', 'signed_hash', 'signed_at')]
SCHEMA = """
create table if not exists authority(id integer primary key check(id = 1), scope text not null, init_id text not null,
    created real not null);
create table if not exists intents(id integer primary key check(id >= 1), cycle_id text not null unique,
    sku text not null, cycle_seq integer not null check(cycle_seq >= 1), quote_id text not null unique,
    review_slot integer not null unique, prior_settlement text, preintent_sha256 text not null unique,
    credits text not null, address text not null, chain_id integer not null, nonce text not null,
    to_addr text not null, value text not null, gas text not null, fee_kind text not null, max_fee text not null,
    priority_fee text not null, data_hex text not null, total_wei text not null, preimage text not null,
    preimage_sha256 text not null, tool_sha256 text not null,
    status text not null check(status in ('presign', 'signed')), signed_hash text unique, created real not null,
    signed_at real, unique(sku, cycle_seq), unique(address, chain_id, nonce));
create table if not exists outcomes(intent_id integer primary key references intents(id), status text not null
    check(status = 'confirmed'), tx_hash text not null, recorded real not null);
create trigger if not exists authority_no_update before update on authority begin select raise(abort, 'immutable'); end;
create trigger if not exists authority_no_delete before delete on authority begin select raise(abort, 'immutable'); end;
create trigger if not exists intents_no_delete before delete on intents begin select raise(abort, 'immutable'); end;
create trigger if not exists outcomes_no_update before update on outcomes begin select raise(abort, 'immutable'); end;
create trigger if not exists outcomes_no_delete before delete on outcomes begin select raise(abort, 'immutable'); end;
create trigger if not exists intents_one_transition before update on intents
    when not (old.status = 'presign' and new.status = 'signed' and old.signed_hash is null
              and new.signed_hash is not null and new.signed_at is not null and """ + \
    ' and '.join(f'new.{c} is old.{c}' for c in _FROZEN) + """)
    begin select raise(abort, 'immutable'); end;
"""


def approval_matches(path):
    """True iff the owner approval file states exactly the scope frozen in CONFIG (read-only check)."""
    try:
        a = json.loads(Path(path).read_text(encoding='utf-8'))
        return (a['schema'] == 'recurring-trade-owner-approval-v1'
                and type(a['additional_lifetime_cap_tokrw']) is int
                and a['additional_lifetime_cap_tokrw'] * 10**18 == CAP_WEI
                and a['resale_replenishes_budget'] is False and a['loan_allowed'] is False
                and a['wallet_role'] == ROLE and a['review_interval_minutes'] * 60 == REVIEW_SECONDS
                and a['initial_eligible_skus'] == list(CONFIG.eligible_skus)
                and a['max_units_per_purchase'] == CONFIG.max_units_per_purchase
                and a['max_own_unsold_or_unresolved_units_per_sku'] == 1
                and a['max_purchases_per_review'] == CONFIG.max_purchases_per_review)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _strict_int(v, name, minimum=0):
    if type(v) is not int or v < minimum:
        raise GuardRejected(f'{name} must be an integer >= {minimum}')
    return v


@dataclass(frozen=True)
class PreIntent:
    """One executor-written immutable cycle record, validated."""
    cycle_id: str
    sku: str
    cycle_seq: int
    quote_id: str
    credits: int
    wei: int
    to: str
    data: bytes
    quote_requested_at: int
    quote_expires_at: int
    prior_settlement: object
    sha256: str


def _parse(path, raw):
    try:
        x = json.loads(raw.decode('utf-8'))
    except ValueError:
        raise GuardRejected(f'unreadable pre-cycle intent {path.name}; nothing signed') from None
    if not isinstance(x, dict) or x.get('schema') != PREINTENT_SCHEMA or x.get('mandate_id') != MANDATE_ID:
        raise GuardRejected(f'pre-cycle intent {path.name} is not of this mandate')
    if frozenset(x) != PREINTENT_KEYS:
        raise GuardRejected(f'pre-cycle intent {path.name} fields are not exactly the contract')
    sku, cid, qid, to, data = x['sku'], x['cycle_id'], x['quote_id'], x['to'], x['data']
    seq = _strict_int(x['cycle_seq'], 'cycle_seq', 1)
    if not isinstance(sku, str) or sku not in ELIGIBLE_SKUS:
        raise GuardRejected(f'{sku!r} is not an eligible SKU of this mandate')
    if cid != f'{sku}.c{seq}' or path.name != f'restock_intent_{cid}.json':
        raise GuardRejected('cycle_id must equal <sku>.c<cycle_seq> and name its file')
    if x['units'] != 1 or type(x['units']) is not int:
        raise GuardRejected('a purchase must be exactly one unit')
    if not isinstance(qid, str) or not qid or len(qid) > 200 or not isinstance(to, str) \
            or not ADDRESS.fullmatch(to) or not isinstance(data, str) or not HEXDATA.fullmatch(data):
        raise GuardRejected('pre-cycle intent fields malformed')
    prior = x['prior_settlement']
    if (seq == 1) != (prior is None) or (prior is not None and (not isinstance(prior, str) or not prior
                                                               or len(prior) > 200)):
        raise GuardRejected('prior_settlement must be null for cycle 1 and a reference for later cycles')
    credits = _strict_int(x['credits'], 'credits', 1)
    wei_s = x['wei']
    if not isinstance(wei_s, str) or not re.fullmatch(r'[1-9][0-9]*', wei_s) or credits * CREDIT_WEI != int(wei_s):
        raise GuardRejected('intent credits x credit_wei != wei')
    req = _strict_int(x['quote_requested_at'], 'quote_requested_at', 1)
    exp = _strict_int(x['quote_expires_at'], 'quote_expires_at', 1)
    return PreIntent(cid, sku, seq, qid, credits, int(wei_s), to, bytes.fromhex(data[2:]), req, exp, prior,
                     hashlib.sha256(raw).hexdigest())


def read_preintents(root):
    """All executor cycle records, keyed by cycle_id; GuardRejected if any is malformed (fail closed)."""
    d = Path(root).resolve() / PREINTENT_DIR
    out = {}
    for path in sorted(d.glob('restock_intent_*.json')) if d.is_dir() else ():
        try:
            raw = path.read_bytes()
        except OSError:
            raise GuardRejected(f'unreadable pre-cycle intent {path.name}; nothing signed') from None
        p = _parse(path, raw)
        out[p.cycle_id] = p
    return out


class RecurringLedger:
    """Separate immutable authority at <root>/.kit/recurring_trade_100_v1.sqlite3 (fixed path) + independent marker."""

    def __init__(self, root, lock_timeout=LOCK_TIMEOUT, expect_init_id=None, clock=time.time):
        self.root, self.expect_init_id, self.clock = Path(root).resolve(), expect_init_id, clock
        self.path = self.root / '.kit' / DB_NAME
        self.lock_timeout = lock_timeout

    @property
    def marker(self):
        return self.path.with_name(DB_NAME + '.init.json')

    def init_id(self):
        """The parent initialization id from the immutable marker, or None."""
        try:
            m = json.loads(self.marker.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None
        ok = isinstance(m, dict) and m.get('scope') == SCOPE and m.get('db') == DB_NAME \
            and isinstance(m.get('init_id'), str) and re.fullmatch(r'[0-9a-f]{32}', m['init_id'])
        return m['init_id'] if ok else None

    def initialize(self):
        """PARENT-ONLY explicit provisioning, exactly once: DB + one authority row + marker. Refuses if either exists."""
        if self.path.exists() or self.marker.exists():
            raise GuardRejected('recurring authority already provisioned (or remnants exist); never re-initialize')
        self.path.parent.mkdir(exist_ok=True)
        init_id = secrets.token_hex(16)
        con = sqlite3.connect(self.path, timeout=self.lock_timeout, isolation_level=None)
        try:
            con.execute('pragma synchronous = full')
            con.executescript(SCHEMA)
            con.execute('begin immediate')
            try:
                if con.execute('select count(*) from authority').fetchone()[0]:
                    raise GuardRejected('concurrent initialization already won')
                con.execute('insert into authority values (1, ?, ?, ?)', (SCOPE, init_id, time.time()))
                con.execute('commit')
            except BaseException:
                if con.in_transaction:
                    con.execute('rollback')
                raise
        finally:
            con.close()
        with open(self.marker, 'x', encoding='utf-8') as f:
            json.dump(dict(scope=SCOPE, init_id=init_id, db=DB_NAME), f)
            f.flush()
            os.fsync(f.fileno())
        return init_id

    def connect(self):
        """Open the parent-provisioned authority; never creates, repairs or re-provisions anything."""
        if not self.path.exists():
            raise GuardUnavailable('recurring authority not provisioned (or deleted); hold, nothing signed')
        init_id = self.init_id()
        if init_id is None or (self.expect_init_id is not None and init_id != self.expect_init_id):
            raise GuardRejected('recurring authority marker missing or not the activated one; hold')
        con = sqlite3.connect(f'file:{self.path.as_posix()}?mode=rw', uri=True, timeout=self.lock_timeout,
                              isolation_level=None)
        try:
            con.execute('pragma synchronous = full')
            if con.execute('select scope, init_id from authority').fetchall() != [(SCOPE, init_id)]:
                raise GuardRejected('persisted recurring authority missing or foreign; hold')
        except sqlite3.Error:
            con.close()
            raise GuardRejected('persisted recurring authority unreadable or foreign; hold') from None
        except BaseException:
            con.close()
            raise
        return con

    def snapshot(self):
        """Read-only view: intents, outcomes and remaining wei (integer arithmetic)."""
        con = self.connect()
        try:
            rows = con.execute('select i.id, i.cycle_id, i.sku, i.cycle_seq, i.quote_id, i.total_wei, i.status, '
                               'i.signed_hash, o.status from intents i left join outcomes o on o.intent_id = i.id '
                               'order by i.id').fetchall()
        finally:
            con.close()
        spent = sum(int(r[5]) for r in rows)
        return dict(intents=[dict(id=r[0], cycle_id=r[1], sku=r[2], cycle_seq=r[3], quote_id=r[4], total_wei=r[5],
                                  status=r[6], signed_hash=r[7], outcome=r[8] or 'UNKNOWN') for r in rows],
                    spent_wei=spent, remaining_wei=CAP_WEI - spent,
                    unresolved=[r[0] for r in rows if r[8] != 'confirmed'])

    def _admit(self, con, t, expect, address, tool_sha, unit_settled):
        con.execute('begin immediate')
        try:
            if con.execute('select scope from authority').fetchall() != [(SCOPE,)]:
                raise GuardRejected('persisted recurring authority does not match this runtime')
            rows = con.execute('select i.id, i.cycle_id, i.sku, i.cycle_seq, i.quote_id, i.total_wei, '
                               'i.preintent_sha256, i.review_slot, i.prior_settlement, o.status from intents i '
                               'left join outcomes o on o.intent_id = i.id order by i.id').fetchall()
            files = read_preintents(self.root)
            for r in rows:                         # admitted cycle records are immutable evidence
                if r[1] not in files:
                    raise GuardRejected(f'admitted pre-cycle intent {r[1]} is missing; hold')
                if files[r[1]].sha256 != r[6]:
                    raise GuardRejected(f'pre-cycle intent {r[1]} changed after admission; hold')
            if any(r[9] != 'confirmed' for r in rows):
                raise GuardRejected('an earlier intent has no confirmed outcome (UNKNOWN); no new admission')
            admitted = {r[1] for r in rows}
            pending = [p for c, p in files.items() if c not in admitted]
            if len(pending) != 1:
                raise GuardRejected(f'need exactly one pending pre-cycle intent, found {len(pending)}')
            p = pending[0]
            now = self.clock()
            if p.quote_expires_at > p.quote_requested_at + QUOTE_TTL or p.quote_requested_at > now:
                raise GuardRejected('quote deadline beyond request start + 120 s (never extended by a fresh clock)')
            if p.quote_expires_at <= now:
                raise GuardRejected('quote expired; obtain a fresh quote')
            to, wei, data = expect
            if p.to.lower() != t.to.lower() or p.wei != t.value or p.data != t.data:
                raise GuardRejected('transaction does not match the pre-cycle intent record')
            same = sorted((r for r in rows if r[2] == p.sku), key=lambda r: r[3])
            if p.cycle_seq != len(same) + 1:
                raise GuardRejected(f'cycle_seq {p.cycle_seq} for {p.sku} must be {len(same) + 1}')
            if same:
                prior = same[-1]
                if unit_settled is None or unit_settled(p.sku, prior[1], p.prior_settlement) is not True:
                    raise GuardRejected(f'prior unit of {p.sku} ({prior[1]}) not proven settled; no rebuy')
            slot = int(now // REVIEW_SECONDS)
            if any(r[7] == slot for r in rows):
                raise GuardRejected('one purchase per review window already admitted')
            if any(r[4] == p.quote_id for r in rows):
                raise GuardRejected('quote already used')
            if con.execute('select 1 from intents where address = ? and chain_id = ? and nonce = ?',
                           (address, t.chain_id, str(t.nonce))).fetchone():
                raise GuardRejected('nonce already used by this authority (replay)')
            spent = sum(int(r[5]) for r in rows)
            if spent + t.total_wei > CAP_WEI:
                raise GuardRejected(f'all-in {t.total_wei} wei exceeds remaining {CAP_WEI - spent} wei')
            cur = con.execute(f"insert into intents ({','.join(COLUMNS)}) values "
                              f"({','.join('?' * len(COLUMNS))})",
                              (len(rows) + 1, p.cycle_id, p.sku, p.cycle_seq, p.quote_id, slot, p.prior_settlement,
                               p.sha256, str(p.credits), address, t.chain_id, str(t.nonce), t.to.lower(),
                               str(t.value), str(t.gas), t.fee_kind, str(t.max_fee), str(t.priority_fee),
                               '0x' + t.data.hex(), str(t.total_wei), t.preimage(), t.preimage_sha256(), tool_sha,
                               'presign', None, now, None))
            con.execute('commit')
            return cur.lastrowid
        except BaseException:
            if con.in_transaction:
                con.execute('rollback')
            raise

    def _record_signed(self, con, intent_id, signed_hash):
        con.execute('begin immediate')
        try:
            n = con.execute("update intents set status = 'signed', signed_hash = ?, signed_at = ? "
                            "where id = ? and status = 'presign'", (signed_hash, time.time(), intent_id)).rowcount
            if n != 1:
                raise sqlite3.IntegrityError('intent not in presign state')
            con.execute('commit')
        except BaseException:
            if con.in_transaction:
                con.execute('rollback')
            raise

    def _confirm(self, intent_id, tx_hash):
        con = self.connect()
        try:
            con.execute('begin immediate')
            try:
                row = con.execute('select i.status, i.signed_hash, o.status from intents i left join outcomes o '
                                  'on o.intent_id = i.id where i.id = ?', (intent_id,)).fetchone()
                if row is None or row[0] != 'signed' or row[2] is not None or not isinstance(tx_hash, str) \
                        or row[1] != tx_hash.lower():
                    raise GuardRejected('confirmation receipt does not match the signed, unresolved intent')
                con.execute("insert into outcomes values (?, 'confirmed', ?, ?)", (intent_id, row[1], time.time()))
                con.execute('commit')
            except BaseException:
                if con.in_transaction:
                    con.execute('rollback')
                raise
        finally:
            con.close()

    def record_confirmed(self, intent_id, tx_hash):
        """Only after official maroo.pay returned (it raises unless the receipt status is 1) the exact signed hash."""
        self._confirm(intent_id, tx_hash)

    def reconcile_confirmed(self, intent_id, receipt):
        """PARENT-ONLY reconciliation of an UNKNOWN intent from an actual chain receipt of the exact signed hash."""
        if not isinstance(receipt, dict) or receipt.get('status') != '0x1' \
                or not isinstance(receipt.get('transactionHash'), str):
            raise GuardRejected('receipt is not a successful receipt; stays UNKNOWN')
        self._confirm(intent_id, receipt['transactionHash'])

    def sign(self, account, tx, expect, tool_sha, unit_settled, admitted):
        """Validate payload == request == immutable pre-cycle record, admit and persist, sign once, persist the hash."""
        t = normalize(tx, CAP_WEI)
        to, wei, data = expect
        if to.lower() != t.to.lower() or wei != t.value or data != t.data:
            raise GuardRejected('transaction does not match the kit.pay request')
        try:
            con = self.connect()
        except sqlite3.Error:
            raise GuardUnavailable('recurring ledger unavailable; nothing signed') from None
        try:
            try:
                admitted.append(self._admit(con, t, expect, account.address, tool_sha, unit_settled))
            except sqlite3.Error:
                raise GuardUnavailable('recurring guard could not persist the intent; nothing signed') from None
            # From here the all-in bound is consumed forever.
            signed = account.sign_transaction(t.to_sign())
            raw = bytes(signed.raw_transaction)
            signed_hash = '0x' + keccak(raw).hex()
            if bytes(signed.hash) != keccak(raw) or Account.recover_transaction(raw) != account.address:
                raise GuardUnavailable('signed transaction does not match the signer; do not broadcast')
            try:
                self._record_signed(con, admitted[-1], signed_hash)
            except Exception:
                raise GuardUnavailable('signed hash not persisted; do not broadcast') from None
            return signed
        finally:
            con.close()


def _deny(tx):
    raise GuardRejected('test/dry-run payment path can never sign')


class _Account:
    __slots__ = ('address', '_sign')

    def __init__(self, account, sign):
        self.address, self._sign = account.address, sign

    def sign_transaction(self, tx):
        return self._sign(tx)


class _Wallet:
    __slots__ = ('address', 'account')

    def __init__(self, wallet, sign):
        self.address, self.account = wallet.address, _Account(wallet.account, sign)


class _Scoped:
    def __init__(self, caps, keys):
        self.caps, self.keys = caps, keys


def tool_logic_sha256(root, tool):
    try:
        return hashlib.sha256((Path(root).resolve() / 'tools' / tool / 'logic.py').read_bytes()).hexdigest()
    except OSError:
        return ''


def recurring_signer(guarded, official, approved_tool_sha256, init_id, unit_settled, clock=time.time):
    """Extend an existing gas-guarded Signer class (old 20/50 routes delegated unchanged) with the safe_restock_100 route.
    approved_tool_sha256: parent-accepted safe_restock_100 logic.py hashes (frozen here).
    init_id: the parent-provisioned authority this activation is bound to (deleted/re-made DB or marker => hold).
    unit_settled(sku, prior_cycle_id, prior_settlement_ref) -> True only when the parent-accepted StageB proof shows
    the previous own unit of that SKU sold and settled; None refuses every same-SKU rebuy."""
    approved = frozenset(approved_tool_sha256)
    if not getattr(guarded, 'gas_budget_guard', False) or not isinstance(init_id, str) \
            or not re.fullmatch(r'[0-9a-f]{32}', init_id) or not approved \
            or not all(isinstance(h, str) and SHA.fullmatch(h) for h in approved) \
            or (unit_settled is not None and not callable(unit_settled)):
        raise GuardRejected('recurring signer must extend the gas-guarded signer with exact sha256/init pins')

    class Signer(guarded):
        recurring_guard = True

        def __init__(self, keys, root):
            super().__init__(keys, root)
            self.recurring_ledger = RecurringLedger(root, expect_init_id=init_id, clock=clock)

        def grant(self, tool, perm, seconds):
            cap = super().grant(tool, perm, seconds)
            if cap is not None:
                self.caps[cap]['logic_sha256'] = tool_logic_sha256(self.root, tool)
            return cap

        def do(self, req):
            c = self.caps.get(req.get('cap'))
            if c is None or c.get('tool') != TOOL or req.get('op') != 'pay':
                return super().do(req)
            if time.time() > c['until']:
                raise PermissionError('no wallet capability for this call')
            if req.get('role') != ROLE:
                raise GuardRejected('recurring guard: only the shop wallet may pay')
            if c.get('trusted_test') or req.get('testing'):
                # Official checks + official zero-hash mock; the key is never reachable on this branch.
                return official.do(_Scoped(self.caps, {ROLE: _Wallet(self.keys[ROLE], _deny)}), dict(req, testing=True))
            if c.get('logic_sha256') not in approved:
                raise GuardRejected('recurring guard: executor logic hash is not parent-accepted')
            try:
                to, wei = req['to'], req['wei']
                if not isinstance(to, str) or not ADDRESS.fullmatch(to) or type(wei) is not int or wei <= 0:
                    raise ValueError
                expect = (to, wei, bytes.fromhex((req.get('data') or '').removeprefix('0x')))
            except (KeyError, TypeError, ValueError):
                raise GuardRejected('recurring guard: malformed pay request') from None
            ledger, admitted = self.recurring_ledger, []

            def sign(tx):
                return ledger.sign(self.keys[ROLE].account, tx, expect, c['logic_sha256'], unit_settled, admitted)
            tx_hash = official.do(_Scoped(self.caps, {ROLE: _Wallet(self.keys[ROLE], sign)}), req)
            ledger.record_confirmed(admitted[-1], tx_hash)       # only reached when maroo.pay saw status 1
            return tx_hash
    Signer.__qualname__ = Signer.__name__ = 'RecurringGuardedSigner'
    return Signer
