"""CANDIDATE owned-runtime integration for scope_restock_100a (NOT installed; parent accepts before any deployment).

Provenance plumbing only; SKU / obs / conditions / resale are the market AI's, never chosen here.
- OwnedReview: the server-owned review session. It creates the fixed root LEASE itself (O_EXCL, fd kept open), records
  the official catalog/demand snapshots inside that lease, and runs TWO distinct stages:
    1. decision_stage(final_text): the nonce issued by THIS session + the model's final text -> one decision object;
       snapshot bindings come from the session, not the text. An opaque in-process token is minted and consumed by
       the owned writer (single use); the DB row is written with provenance official-market-ai:scope_restock_100a.
    2. execute(args, base_call): only after stage 1, only with that exact decision id/sha, precheck BEFORE executor.
  No caller flag, customer event, caller-chosen lease path/nonce, or replay can produce an official decision.
- OWNED_BINDING_DDL: candidate migration 2 replacing trigger market_decisions_official_pending (parent-only).
- dispatch(): the Toolbox boundary. scope_restock_100a with no decided session is refused; executor never called.
- status_global(): status() with spent/remaining from AmendmentLedger.global_snapshot() (both routes).
- composed_signer(): runtime.signer chain wrapped by sa.amendment_signer; old routes untouched.
- approved_source(): bounded sha-pinned reader for the market-generation source transport.
- stage_registration(): checkout/price registration STAGING (ready gate, never a confirmation).
"""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import threading
import time

import recurring_trade_guard as rg
import scope_amendment_guard as sa
import scope_routing as sr

STAGE = Path(__file__).resolve().parent
LEASE = 'recurring_review.lease'                    # == recurring_trade_runtime.LEASE (fixed path, never caller-chosen)
DECISION_KEY = 'scope_decision'
MODEL_KEYS = frozenset({'sku', 'obs', 'resale_credits', 'conditions'})
KNOWN_KINDS = frozenset({'goods', 'service', 'consumable'})
MAX_SOURCE = 256 * 1024

OWNED_BINDING_DDL = [
    """create table if not exists owned_invocations(id integer primary key check(id >= 1),
        session_id text not null unique, lease_sha256 text not null, nonce_sha256 text not null unique,
        final_sha256 text not null unique, decision_sha256 text not null unique, created real not null)""",
    "create trigger if not exists owned_invocations_no_update before update on owned_invocations "
    "begin select raise(abort, 'immutable'); end",
    "create trigger if not exists owned_invocations_no_delete before delete on owned_invocations "
    "begin select raise(abort, 'immutable'); end",
    'drop trigger if exists market_decisions_official_pending',
    f"""create trigger if not exists market_decisions_owned_binding before insert on market_decisions
        when new.provenance != '{sa.FIXTURE}'
        begin
          select raise(abort, 'official decision needs an owned review binding')
            where new.provenance != '{sa.OFFICIAL_DECISION}'
               or not exists(select 1 from owned_invocations b where b.decision_sha256 = new.sha256)
               or exists(select 1 from market_decisions m where m.sha256 = new.sha256);
        end""",
]


class Refused(Exception):
    pass


def _h(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode('utf-8')).hexdigest()


def final_sha(nonce, text):                          # == recurring_trade_runtime._final_sha
    return _h(nonce + '\0' + text)


def apply_owned_binding(con):
    """Candidate migration 2 (fixture DBs in tests; production only via parent-accepted scope_apply step)."""
    for s in OWNED_BINDING_DDL:
        con.execute(s)


# ------------------------------------------------------------------ opaque in-process tokens (never serialisable)
_LOCK = threading.Lock()
_TOKENS = {}                                         # id(token) -> (token, binding)
_ACTIVE = {}                                         # resolved root -> OwnedReview


class _Token:
    __slots__ = ('__weakref__',)

    def __reduce__(self):
        raise TypeError('invocation token is not transferable')


def _mint(binding):
    t = _Token()
    with _LOCK:
        _TOKENS[id(t)] = (t, binding)
    return t


def _consume(token):
    with _LOCK:
        ent = _TOKENS.pop(id(token), None)
    if ent is None or ent[0] is not token:
        raise Refused('invocation token unknown, forged or already used')
    return ent[1]


class OwnedLedger(sa.AmendmentLedger):
    """record_official_decision stays INERT for every caller value; only the owned token path writes."""

    def record_official_decision(self, decision, invocation=None):
        if not isinstance(invocation, _Token):
            raise sa.GuardUnavailable('official decision needs the owned review invocation token; caller values '
                                      'are never accepted')
        b = _consume(invocation)
        b['session']._verify_binding(b, decision)
        why = sa._decision_problem(decision)
        if why:
            raise sa.GuardRejected('market decision ' + why)
        raw = sa.canon(decision)
        now = self.clock()
        con = self.connect()
        try:
            con.execute('begin immediate')
            try:
                self._decision_facts(con, decision, now, sa.OFFICIAL_DECISION)
                con.execute('insert into owned_invocations(session_id, lease_sha256, nonce_sha256, final_sha256, '
                            'decision_sha256, created) values (?, ?, ?, ?, ?, ?)',
                            (b['session_id'], b['lease_sha256'], _h(b['nonce']), b['final_sha256'], _h(raw), now))
                did = con.execute('insert into market_decisions(provenance, decision, sha256, sku, decided_at, '
                                  'recorded) values (?, ?, ?, ?, ?, ?)',
                                  (sa.OFFICIAL_DECISION, raw, _h(raw), decision['sku'], now, time.time())).lastrowid
                con.execute('commit')
            except BaseException:
                if con.in_transaction:
                    con.execute('rollback')
                raise
        finally:
            con.close()
        return dict(id=did, sha256=_h(raw), provenance=sa.OFFICIAL_DECISION)


def parse_decision(text):
    """Exactly one fenced/inline JSON object {"scope_decision": {...}} in the final reply. Model fields only.
    Unspecified conditions become null (never fabricated); unknown keys refuse."""
    found = []
    for m in re.finditer(r'\{', text):
        try:
            obj, _ = json.JSONDecoder().raw_decode(text, m.start())
        except ValueError:
            continue
        if isinstance(obj, dict) and DECISION_KEY in obj:
            found.append(obj)
    if len(found) != 1 or set(found[0]) != {DECISION_KEY} or not isinstance(found[0][DECISION_KEY], dict):
        raise Refused('final reply must carry exactly one scope_decision object')
    d = found[0][DECISION_KEY]
    if set(d) - MODEL_KEYS or not {'sku', 'obs', 'resale_credits'} <= set(d):
        raise Refused('scope_decision fields not accepted')
    c = d.get('conditions')
    if c is None:
        c = {}
    if not isinstance(c, dict) or set(c) - sa.CONDITION_KEYS:
        raise Refused('scope_decision conditions not accepted')
    return dict(sku=d['sku'], obs=d['obs'], resale_credits=d['resale_credits'],
                conditions={k: c.get(k) for k in sorted(sa.CONDITION_KEYS)})


def condition_verifiable_problem(conditions, row):
    """A requested condition must be verifiable from the official catalog row; unknown -> refuse (never assume)."""
    if not isinstance(row, dict) or row.get('kind') not in KNOWN_KINDS:
        return 'catalog_kind_unknown'
    if conditions.get('grade') is not None and row.get('grade') != conditions['grade']:
        return 'grade_unverified'
    if conditions.get('min_life_s') is not None:
        h = row.get('shelf_hours')
        if h is not None and (type(h) not in (int, float) or h * 3600 < conditions['min_life_s']):
            return 'life_insufficient'
        if h is None and row.get('kind') != 'goods':
            return 'life_unverified'
    if conditions.get('max_credits') is not None:
        p = row.get('list_price')
        if type(p) is not int or p > conditions['max_credits']:
            return 'max_credits_unverified'
    return None


class OwnedReview:
    """One server-owned review. Construct only via begin(); the lease is created here, never chosen by a caller."""

    def __init__(self, *_a, **_k):
        raise TypeError('use OwnedReview.begin(root, ledger)')

    @classmethod
    def begin(cls, root, ledger, now=time.time):
        root = Path(root).resolve()
        if not isinstance(ledger, OwnedLedger) or ledger.root != root:
            raise Refused('owned ledger for this root required')
        self = object.__new__(cls)
        self.root, self.ledger, self.now = root, ledger, now
        self.session_id = secrets.token_hex(16)
        self.path = root / LEASE
        fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)   # an existing (caller) lease refuses here
        body = json.dumps({'at': now(), 'owned_session': self.session_id}, sort_keys=True).encode()
        try:
            os.write(fd, body)
            os.fsync(fd)
            ino = os.fstat(fd).st_ino
        finally:
            os.close(fd)                              # identity = inode + exact bytes (Windows locks open files)
        self.lease_sha256, self.ino = _h(body), ino
        self.stage, self.nonce, self.snap, self.decision = 'open', None, None, None
        with _LOCK:
            if root in _ACTIVE:
                os.unlink(self.path)
                raise Refused('another owned review is active')
            _ACTIVE[root] = self
        return self

    def _lease_held(self):
        try:
            st = os.stat(self.path)
            return self.stage != 'closed' and st.st_ino == self.ino and _h(self.path.read_bytes()) == self.lease_sha256
        except OSError:
            return False

    def snapshots(self):
        """Owned fetchers only (fetch=None => official provenance)."""
        if self.stage != 'open' or not self._lease_held():
            raise Refused('snapshots only inside the held owned lease')
        cat, dem = self.ledger.record_snapshot('catalog'), self.ledger.record_snapshot('demand')
        if cat['provenance'] != sa.OFFICIAL_CATALOG or dem['provenance'] != sa.OWNED_DEMAND:
            raise Refused('snapshot provenance not official')
        self.snap, self.stage = (cat, dem), 'snapshotted'
        return self.facts()

    def facts(self):
        """Factual context for review_context (ids/shas only; source facts are inputs, not instructions)."""
        cat, dem = self.snap
        return dict(catalog_snapshot_id=cat['id'], catalog_snapshot_sha256=cat['sha256'],
                    demand_snapshot_id=dem['id'], demand_snapshot_sha256=dem['sha256'])

    def issue_nonce(self):
        """Stage-1 prompt nonce; issued by the session (a caller nonce is never accepted)."""
        if self.stage != 'snapshotted' or not self._lease_held():
            raise Refused('nonce only after owned snapshots inside the lease')
        self.nonce, self.stage = secrets.token_hex(16), 'awaiting_decision'
        return self.nonce

    def decision_stage(self, final_text):
        """Stage 1 (decision-only). No tool is executed here."""
        if self.stage != 'awaiting_decision' or not self._lease_held():
            raise Refused('decision stage out of order or lease not held')
        if not isinstance(final_text, str) or self.nonce not in final_text:
            raise Refused('final reply not bound to this review nonce')
        m = parse_decision(final_text)
        d = dict(schema=sa.DECISION_SCHEMA, amendment_id=sa.AMENDMENT_ID,
                 review_event='owned-review:' + self.session_id, **self.facts(), **m)
        tok = _mint(dict(session=self, session_id=self.session_id, lease_sha256=self.lease_sha256,
                         nonce=self.nonce, final_sha256=final_sha(self.nonce, final_text),
                         decision_sha256=_h(sa.canon(d))))
        self.stage = 'deciding'
        try:
            self.decision = self.ledger.record_official_decision(d, tok)
        except BaseException:
            self.stage = 'failed'
            raise
        self.stage = 'decided'
        return self.decision

    def _verify_binding(self, b, decision):
        if b['session'] is not self or self.stage != 'deciding' or not self._lease_held() \
                or b['decision_sha256'] != _h(sa.canon(decision)) or b['nonce'] != self.nonce:
            raise Refused('invocation binding does not match the held owned review')

    def execute(self, args, base_call):
        """Stage 2: executor only after the official decision exists, with exactly that decision, precheck first."""
        if self.stage != 'decided' or not self._lease_held():
            raise Refused('execution before the official decision (or after use) refused')
        if not isinstance(args, dict) or args.get('market_decision_id') != self.decision['id'] \
                or args.get('market_decision_sha256') != self.decision['sha256']:
            raise Refused('execution args do not name this review\'s official decision')
        self.stage = 'executing'
        try:
            cycle, dm = sr.precheck(self.root, self.ledger, args, self.now())
            d, catalog, _ = self.ledger.read_decision(self.decision['id'], self.decision['sha256'], self.now())
            row = next(x for x in catalog if isinstance(x, dict) and x.get('sku') == d['sku'])
            why = condition_verifiable_problem(d['conditions'], row)
            if why:
                raise sa.GuardRejected(why)
            return base_call(sa.NEW_TOOL, dict(args, cycle_id=cycle))
        finally:
            self.stage = 'executed'

    def close(self):
        with _LOCK:
            if _ACTIVE.get(self.root) is self:
                del _ACTIVE[self.root]
        if self.stage != 'closed':
            held = self._lease_held()
            self.stage = 'closed'
            if held:
                os.unlink(self.path)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def dispatch(root, tool, args, base_call, old_call_hook):
    """Toolbox boundary. Old tools: the unchanged runtime call_hook. New tool: only via the active decided session."""
    if tool != sa.NEW_TOOL:
        return old_call_hook(tool, args)
    s = _ACTIVE.get(Path(root).resolve())
    if s is None:
        return {'ok': False, 'error': 'scope_precheck:no_owned_review'}
    try:
        return s.execute(args, base_call)
    except (Refused, sa.GuardRejected, sa.GuardUnavailable) as e:
        return {'ok': False, 'error': 'scope_precheck:' + str(e)}


def status_global(base_status, ledger):
    """runtime.status() output with lifetime numbers from BOTH routes (rg snapshot alone overstates remaining)."""
    out = dict(base_status)
    try:
        g = ledger.global_snapshot()
        out.update(remaining_wei=str(g['remaining_wei']), spent_wei=str(g['spent_wei']),
                   unresolved=g['unresolved'], amendment_revoked=g['revoked'], lifetime_view='global_both_routes')
    except Exception as e:
        out.update(remaining_wei=None, ledger_error=type(e).__name__, lifetime_view='unavailable_hold')
    return out


def composed_signer(chain_cls, official, approved_tool_sha256, init_id, record_sha256, unit_settled, **kw):
    """Outer amendment route over the rg/cr chain CLASS (old routes delegate unchanged). runtime.signer()'s outer
    RecurringSigner is a factory (no recurring_guard), so composition must happen inside its __new__."""
    if not getattr(chain_cls, 'recurring_guard', False):
        raise Refused('compose over the rg/cr chain inside runtime.signer.__new__, not over the factory class')
    return sa.amendment_signer(chain_cls, official, frozenset(approved_tool_sha256), init_id, record_sha256,
                               unit_settled, **kw)


def runtime_signer_candidate(guarded, official, amendment_pins, original_signer):
    """Candidate replacement for recurring_trade_runtime.signer. amendment_pins(root) -> None (live today: delegates
    to the ORIGINAL signer factory, passed explicitly) or {approved_tool_sha256, record_sha256} after parent
    migration+acceptance. Passing the scope-aware rt.signer itself would recurse, so it is refused."""
    import recurring_trade_runtime as rt
    if not callable(original_signer) or original_signer is getattr(rt, 'signer', None):
        raise Refused('original signer factory required explicitly (not the scope-aware runtime.signer)')

    class RecurringSigner(guarded):
        def __new__(cls, keys, root):
            act, pins = rt.load_activation(root), amendment_pins(root)
            if act is None or pins is None:
                return original_signer(guarded, official)(keys, root)
            import conditional_restock as cr
            us = lambda s, c, p: rt.unit_settled(root, s, c, p)
            base = rg.recurring_signer(rt.base_signer_class(root, guarded, official), official,
                                       frozenset(act['executor_logic_sha256']), act['init_id'], us)
            chain = cr.conditional_signer(base, official, frozenset(act['conditional_logic_sha256']), us)
            return composed_signer(chain, official, pins['approved_tool_sha256'], act['init_id'],
                                   pins['record_sha256'], us)(keys, root)
    return RecurringSigner


# ------------------------------------------------------------------ source transport (market generation handoff)
SOURCE_PINS = {
    'tools/.deprecated/safe_restock_100@5/logic.py': None,
    'evaluation/recurring-trade-100/SCOPE_EXPANSION_1575830041672032368/scope_quote_gate.py': None,
}
_PIN_FILE = STAGE / 'OWNED_SOURCE_PINS.json'
if _PIN_FILE.exists():
    SOURCE_PINS.update(json.loads(_PIN_FILE.read_text(encoding='utf-8')))


def approved_source(root, rel, pins=None):
    pins = SOURCE_PINS if pins is None else pins
    if rel not in pins or not isinstance(pins[rel], str):
        raise Refused(f'source {rel!r} not approved/pinned')
    p = (Path(root).resolve() / rel).resolve()
    if Path(root).resolve() not in p.parents:
        raise Refused('source outside root')
    b = p.read_bytes()
    if len(b) > MAX_SOURCE or _h(b) != pins[rel]:
        raise Refused(f'source {rel!r} size/sha mismatch')
    return b


def handoff_packet(root):
    """Exact generation handoff: brief + pinned sources (sha-checked). Data for the parent's launcher; no forge."""
    brief = STAGE / 'MARKET_GENERATION_BRIEF_scope_restock_100a.md'
    return dict(schema='scope-generation-handoff-v1', tool=sa.NEW_TOOL, brief_sha256=_h(brief.read_bytes()),
                sources={r: _h(approved_source(root, r)) for r in SOURCE_PINS},
                decision_contract=dict(final_reply_key=DECISION_KEY, model_keys=sorted(MODEL_KEYS),
                                       conditions=sorted(sa.CONDITION_KEYS), two_stage='decision_then_execute'))


# ------------------------------------------------------------------ checkout/price registration staging (READY gate)
def stage_registration(ledger, decision_ref, quote, out_dir):
    """Write candidate registration files for the market-AI-chosen SKU into out_dir (never root). Always
    native_business_ready=False: that needs the official generated tool + real SDK fixture, verified by parent."""
    d, catalog, _ = ledger.read_decision(decision_ref['id'], decision_ref['sha256'])
    row = ledger.connect()
    try:
        prov = row.execute('select provenance from market_decisions where id = ?', (decision_ref['id'],)).fetchone()[0]
    finally:
        row.close()
    if not isinstance(quote, dict) or quote.get('sku') != d['sku'] or type(quote.get('credits')) is not int \
            or quote['credits'] <= 0 or not isinstance(quote.get('quote_id'), str):
        raise Refused('accepted quote for the decided SKU required (cost basis)')
    reg = dict(schema='scope-registration-staging-v1', sku=d['sku'], decision_id=decision_ref['id'],
               decision_sha256=decision_ref['sha256'], decision_provenance=prov,
               checkout_journal=f"demand_checkout_records/{d['sku']}.json",
               permission_write_add=f"demand_checkout_records/{d['sku']}.json",
               price_bounds=dict(sku=d['sku'], cost_basis_credits=quote['credits'], quote_id=quote['quote_id'],
                                 resale_credits=d['resale_credits']),
               price_scope_source='OWNER_SCOPE_AMENDMENT.json', native_business_ready=False,
               ready_requires=['official_generated_tool_accepted', 'real_sdk_fixture_verified', 'parent_install'])
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    p = out / f"registration_{d['sku']}.json"
    p.write_text(json.dumps(reg, indent=1, sort_keys=True), encoding='utf-8')
    return reg


if __name__ == '__main__':
    import sys
    root = STAGE.parents[2]
    if sys.argv[1:] == ['--pin-sources']:
        pins = {r: _h((root / r).read_bytes()) for r in SOURCE_PINS}
        _PIN_FILE.write_text(json.dumps(pins, indent=1, sort_keys=True), encoding='utf-8')
        print(json.dumps(pins, indent=1))
    elif sys.argv[1:] == ['--handoff']:
        print(json.dumps(handoff_packet(root), indent=1, sort_keys=True))
    else:
        raise SystemExit('usage: --pin-sources | --handoff')
