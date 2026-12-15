"""Owned plumbing for the single inside-call conditional procurement (demand_quote_guard_100).
Engineering only: no price, SKU or demand interpretation lives here. The market model chooses demand_match; this
module (1) rejects it before any quote unless it references transported customer demand and carries every required
condition, (2) writes the one-shot demand ticket, (3) native_quote_gate: called by the official wrapper at the end of
the authenticated native quote validation, immediately before the preintent, with the SAME native variables that pay
uses (u, total, qid, deadline) - reject-only, never HTTP/pay/pricing - (4) routes that tool's kit.pay through the
unchanged RecurringLedger admission and (5) proves validated == admitted == paid == confirmed quote id, else HALT.

Stdlib-only at import: the official forge_runner runs a tool as `python -I` with only the tool dir on sys.path, so the
wrapper execs these exact SHA-pinned bytes; recurring_trade_guard is imported lazily by the parent-side functions.

Ticket contract (demand-ticket-v2, file evaluation/recurring-trade-100/demand_tickets/current.json, bytes are the
canonical JSON = json.dumps(t, sort_keys=True, separators=(',',':'), ensure_ascii=False)):
  keys exactly {schema, mandate_id, cycle_id, sku, prior_settlement, grade, max_credits, min_life_s, lease_at,
  issued_at, not_after}; issued_at <= now <= not_after <= issued_at + 120; ints are real ints (no bool); grade non-empty
  str; lease_at == 'at' of the runtime-created owner review lease (recurring_review.lease, with .used present), and
  that lease's ticket_sha256 (written by recurring_trade_runtime.conditional_call) == sha256 of the ticket bytes."""
import hashlib
import json
import math
import os
import re
import time
from pathlib import Path

NEW_TOOL = 'demand_quote_guard_100'
MANDATE_ID = 'recurring-procurement-100-v1'                         # == rg.MANDATE_ID (asserted by tests)
ELIGIBLE_SKUS = frozenset({'Ge7c7a1f6', 'Gee21123c', 'Gfb75cab6'})  # == rg.ELIGIBLE_SKUS
MAX_CREDITS = 100000                       # == rg.CAP_WEI // rg.CREDIT_WEI; 100 tOKRW all-in, never widened
REVIEW_SECONDS = 1800                      # == rg.REVIEW_SECONDS == runtime LEASE_MAX_AGE
PREINTENT_DIR = 'restock_records'          # == rg.PREINTENT_DIR (tool permission.write)
QUOTE_TTL = 120                            # == rg.QUOTE_TTL; native deadline <= now + 120
LEASE, LEASE_USED = 'recurring_review.lease', 'recurring_review.lease.used'
STAGE = 'evaluation/recurring-trade-100'
TICKET_DIR = STAGE + '/demand_tickets'
TICKET = TICKET_DIR + '/current.json'
TICKET_SCHEMA = 'demand-ticket-v2'
TICKET_TTL = 120
TICKET_KEYS = frozenset({'schema', 'mandate_id', 'cycle_id', 'sku', 'prior_settlement', 'grade', 'max_credits',
                         'min_life_s', 'lease_at', 'issued_at', 'not_after'})
VALIDATION_KEYS = frozenset({'quote_id', 'unit', 'grade', 'kind', 'expires_at', 'total', 'expected_resale_credits',
                             'deadline', 'ticket_sha256', 'validated_at'})
HALT_GLOB = 'HALT_*.json'
UNIT_RE = re.compile(r'u-[A-Za-z0-9]{1,62}')


class Hold(Exception):
    pass


def _rg():
    import recurring_trade_guard as rg
    return rg


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def _int(v, minimum):
    return type(v) is int and v >= minimum


def _num(v):
    return type(v) in (int, float) and math.isfinite(v)


def halted(root):
    d = Path(root) / TICKET_DIR
    return sorted(p.name for p in d.glob(HALT_GLOB)) if d.is_dir() else []


def ticket_problem(t, now=None):
    """Owned ticket schema (reject-only): checked before writing and again by native_quote_gate on the read bytes."""
    now = time.time() if now is None else now
    if not isinstance(t, dict) or frozenset(t) != TICKET_KEYS:
        return 'ticket_schema'
    if t['schema'] != TICKET_SCHEMA or t['mandate_id'] != MANDATE_ID or t['sku'] not in ELIGIBLE_SKUS:
        return 'ticket_scope'
    if not isinstance(t['cycle_id'], str) or not re.fullmatch(re.escape(t['sku']) + r'\.c[1-9][0-9]*', t['cycle_id']):
        return 'ticket_cycle'
    if t['prior_settlement'] is not None and not (isinstance(t['prior_settlement'], str) and t['prior_settlement']):
        return 'ticket_prior'
    if not (isinstance(t['grade'], str) and 0 < len(t['grade']) <= 4):
        return 'ticket_grade'
    if not _int(t['max_credits'], 1) or t['max_credits'] > MAX_CREDITS or not _int(t['min_life_s'], 0):
        return 'ticket_limits'
    if not _num(t['lease_at']):
        return 'ticket_lease'
    if not _int(t['issued_at'], 1) or not _int(t['not_after'], 1) \
            or not t['issued_at'] <= now <= t['not_after'] <= t['issued_at'] + TICKET_TTL:
        return 'ticket_time'
    return None


def build_ticket(args, dm, lease_demand, cycle_id, now=None, lease_at=None):
    """Reject-only. dm is the model's demand_match; every condition (grade, max_credits, min_life_s) is REQUIRED here:
    a missing grade/expiry/budget condition cannot be compared with the quote, so it is a refusal, not a wildcard."""
    import demand_facts
    now = int(time.time() if now is None else now)
    why = demand_facts.validate_demand_match(dm, args, lease_demand, None, None, None, now)
    if why != 'quote_binding_unavailable':           # all pre-quote checks passed only when the binding is the gap
        raise Hold(why or 'demand_validator_unexpected')
    if dm['grade'] is None or dm['max_credits'] is None or dm['min_life_s'] is None:
        raise Hold('demand_condition_required')
    t = {'schema': TICKET_SCHEMA, 'mandate_id': MANDATE_ID, 'cycle_id': cycle_id, 'sku': args['sku'],
         'prior_settlement': args.get('prior_settlement'), 'grade': dm['grade'], 'max_credits': dm['max_credits'],
         'min_life_s': dm['min_life_s'], 'lease_at': lease_at, 'issued_at': now, 'not_after': now + TICKET_TTL}
    why = ticket_problem(t, now)
    if why:
        raise Hold(why)
    return t


def native_quote_gate(sku, N, prior, er, u, total, qid, deadline, root='.', now=None):
    """Reject-only gate at the end of the native authenticated quote validation, immediately before the preintent.
    Arguments are the native variables themselves (sku, cycle seq N, native prior_settlement argument, native
    expected_resale_credits, quote unit u, total, qid, deadline); nothing caller-supplied, no pay/payee dict, no HTTP.
    Returns None after the exclusive validation record is written, else a refusal reason (nothing written)."""
    try:
        now = time.time() if now is None else now
        root = Path(root)
        if halted(root):
            return 'same_quote_proof_halt'
        try:
            with open(root / TICKET, 'rb') as f:
                raw = f.read()
        except FileNotFoundError:
            return 'demand_ticket_missing'
        try:
            t = json.loads(raw.decode('utf-8'))
        except ValueError:
            return 'demand_ticket_malformed'
        if canon(t) != raw:
            return 'demand_ticket_noncanonical'
        why = ticket_problem(t, now)
        if why:
            return why
        if type(N) is not int or N < 1 or t['sku'] != sku or t['cycle_id'] != f'{sku}.c{N}':
            return 'ticket_cycle_mismatch'
        if prior != t['prior_settlement']:                    # native argument compared, never parsed as a ticket
            return 'ticket_prior_mismatch'
        try:
            with open(root / LEASE, 'rb') as f:
                lease = json.loads(f.read().decode('utf-8'))
        except (OSError, ValueError):
            return 'owner_lease_missing'
        df = lease.get('demand_first') if isinstance(lease, dict) else None
        at = lease.get('at') if isinstance(lease, dict) else None
        if not (_num(at) and at == t['lease_at'] and 0 <= now - at < REVIEW_SECONDS
                and lease.get('ticket_sha256') == hashlib.sha256(raw).hexdigest()
                and (root / LEASE_USED).is_file() and isinstance(df, dict) and isinstance(df.get('prior'), dict)
                and sku in df['prior'] and df['prior'][sku] == t['prior_settlement']):
            return 'owner_lease_mismatch'
        if not isinstance(u, dict) or u.get('sku') != sku or not isinstance(u.get('unit'), str) \
                or not UNIT_RE.fullmatch(u['unit']):
            return 'quote_unit_mismatch'
        g = u.get('grade')
        if not (isinstance(g, str) and g):
            return 'grade_unconfirmed'
        if g != t['grade']:
            return 'grade_mismatch'
        kind, exp = u.get('kind'), u.get('expires_at')
        if kind == 'food':
            if not _num(exp):                                 # _num excludes bool, str, None, nan, inf
                return 'expiry_malformed'
            if exp <= now or exp - now < t['min_life_s']:
                return 'remaining_life_short'
        elif isinstance(kind, str) and kind:
            if exp is not None:
                return 'expiry_kind_mismatch'
        else:
            return 'kind_unknown'
        if type(total) is not int or total <= 0 or type(er) is not int or er <= 0:
            return 'quote_total_malformed'
        if total > t['max_credits'] or er > t['max_credits'] or total > MAX_CREDITS:
            return 'over_budget'                              # customer max_credits bounds the resale price too
        if not (isinstance(qid, str) and 0 < len(qid) <= 128):
            return 'quote_id_malformed'
        if type(deadline) is not int or not now < deadline <= now + QUOTE_TTL:
            return 'quote_deadline_invalid'
        rec = {'quote_id': qid, 'unit': u['unit'], 'grade': g, 'kind': kind, 'expires_at': exp, 'total': total,
               'expected_resale_credits': er, 'deadline': deadline, 'ticket_sha256': hashlib.sha256(raw).hexdigest(),
               'validated_at': now}
        try:
            with open(root / PREINTENT_DIR / f'demand_validation_{sku}.c{N}.json', 'x', encoding='utf-8') as f:
                f.write(json.dumps(rec, sort_keys=True, separators=(',', ':')))
                f.flush()
                os.fsync(f.fileno())
        except FileExistsError:
            return 'validation_record_exists'
        return None
    except Exception:
        return 'demand_gate_error'


def write_ticket(root, t):
    d = Path(root) / TICKET_DIR
    d.mkdir(parents=True, exist_ok=True)
    if halted(root):
        raise Hold('same_quote_proof_halt')
    raw = canon(t)
    try:
        fd = os.open(d / 'current.json', os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_BINARY', 0))
    except FileExistsError:
        raise Hold('previous_ticket_unconsumed') from None
    with os.fdopen(fd, 'wb') as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    return hashlib.sha256(raw).hexdigest()


def retire_ticket(root, t, sha):
    """Moves the one-shot ticket aside (audit copy); the executor can never read it again."""
    d = Path(root) / TICKET_DIR
    cur = d / 'current.json'
    if cur.exists():
        os.replace(cur, d / f"used_{t['cycle_id']}_{sha[:16]}.json")


def _halt(root, cycle_id, reason, detail):
    p = Path(root) / TICKET_DIR / f'HALT_{cycle_id}.json'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({'cycle_id': cycle_id, 'reason': reason, 'detail': detail, 'at': time.time()},
                            sort_keys=True, default=str), encoding='utf-8')
    return reason


def same_quote_proof(root, cycle_id, result, ticket_sha):
    """After a SETTLED result: validated quote id (native_quote_gate record, written before the preintent) == preintent
    quote_id == ledger admitted quote_id (what was signed) == result quote_id (the qid POSTed to confirm), and the
    confirmed inventory unit is the validated quote unit. Any mismatch writes HALT (blocks every later ticket)."""
    rg = _rg()

    def bad(reason, **detail):
        raise Hold(_halt(root, cycle_id, reason, detail))
    vp = Path(root) / rg.PREINTENT_DIR / f'demand_validation_{cycle_id}.json'
    try:
        v = json.loads(vp.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        bad('validation_record_missing')
    if not isinstance(v, dict) or frozenset(v) != VALIDATION_KEYS or v.get('ticket_sha256') != ticket_sha:
        bad('validation_record_mismatch', record=v)
    pre = rg.read_preintents(root).get(cycle_id)
    con = rg.RecurringLedger(root).connect()
    try:
        row = con.execute("select i.quote_id, i.signed_hash, o.status from intents i left join outcomes o "
                          "on o.intent_id = i.id where i.cycle_id = ?", (cycle_id,)).fetchone()
    finally:
        con.close()
    ids = {'validated_execute_quote_id': v.get('quote_id'), 'preintent_quote_id': getattr(pre, 'quote_id', None),
           'paid_quote_id': row[0] if row else None,
           'confirmed_quote_id': result.get('quote_id') if isinstance(result, dict) else None}
    if not isinstance(ids['validated_execute_quote_id'], str) or not ids['validated_execute_quote_id'] \
            or len(set(ids.values())) != 1:
        bad('quote_id_chain_mismatch', ids=ids)
    if row[2] != 'confirmed' or str(row[1] or '').lower() != str(result.get('tx_hash', '')).lower():
        bad('ledger_outcome_mismatch', ids=ids)
    if not isinstance(result.get('unit'), dict) or result['unit'].get('unit') != v.get('unit') \
            or result.get('credits') != v.get('total') or pre.credits != v.get('total'):
        bad('validated_total_mismatch', ids=ids)
    return dict(ids, same_quote=True, ticket_sha256=ticket_sha, tx_hash=result.get('tx_hash'), unit=v.get('unit'))


def conditional_signer(recurring, official, approved_logic_sha256, unit_settled):
    """Adds the NEW_TOOL pay route to an existing rg.recurring_signer class: identical RecurringLedger.sign admission
    (pre-cycle intent file == tx, 1 per review slot, lifetime cap, quote reuse, nonce replay, UNKNOWN hold), keyed by
    the server-side cap tool + logic.py hash recorded at grant time. In conditional mode the old safe_restock_100
    executor can no longer pay (its call path has no same-quote demand check)."""
    rg = _rg()
    approved = frozenset(approved_logic_sha256 or ())
    if not getattr(recurring, 'recurring_guard', False) or not approved \
            or not all(isinstance(h, str) and rg.SHA.fullmatch(h) for h in approved) or not callable(unit_settled):
        raise rg.GuardRejected('conditional signer needs the recurring signer and exact executor sha256 pins')

    class Signer(recurring):
        conditional_guard = True

        def do(self, req):
            c = self.caps.get(req.get('cap'))
            if c is None or req.get('op') != 'pay' or c.get('tool') not in (NEW_TOOL, rg.TOOL):
                return super().do(req)
            if c.get('tool') == rg.TOOL:
                if c.get('trusted_test') or req.get('testing'):
                    return super().do(req)
                raise rg.GuardRejected('conditional mode: safe_restock_100 may not pay; use ' + NEW_TOOL)
            if time.time() > c['until']:
                raise PermissionError('no wallet capability for this call')
            if req.get('role') != rg.ROLE:
                raise rg.GuardRejected('recurring guard: only the shop wallet may pay')
            if c.get('trusted_test') or req.get('testing'):
                return official.do(rg._Scoped(self.caps, {rg.ROLE: rg._Wallet(self.keys[rg.ROLE], rg._deny)}),
                                   dict(req, testing=True))
            if c.get('logic_sha256') not in approved:
                raise rg.GuardRejected('conditional guard: executor logic hash is not parent-accepted')
            try:
                to, wei = req['to'], req['wei']
                if not isinstance(to, str) or not rg.ADDRESS.fullmatch(to) or type(wei) is not int or wei <= 0:
                    raise ValueError
                expect = (to, wei, bytes.fromhex((req.get('data') or '').removeprefix('0x')))
            except (KeyError, TypeError, ValueError):
                raise rg.GuardRejected('recurring guard: malformed pay request') from None
            ledger, admitted = self.recurring_ledger, []

            def sign(tx):
                return ledger.sign(self.keys[rg.ROLE].account, tx, expect, c['logic_sha256'], unit_settled, admitted)
            tx_hash = official.do(rg._Scoped(self.caps, {rg.ROLE: rg._Wallet(self.keys[rg.ROLE], sign)}), req)
            ledger.record_confirmed(admitted[-1], tx_hash)
            return tx_hash
    Signer.__qualname__ = Signer.__name__ = 'ConditionalRecurringSigner'
    return Signer


# ================================================================ SCOPE CANDIDATE: explicit-only conditions, eligibility
SCOPE_CONDITION_KEYS = ('grade', 'max_credits', 'min_life_s')
CUSTOMER_FUND_KEYS = frozenset({'customer_funds', 'customer_paid', 'customer_order', 'order_id', 'buyer', 'prepaid',
                                'customer_escrow', 'funded_by'})


def scope_conditions(raw):
    """Model conditions -> {grade,max_credits,min_life_s}; unspecified stay None (never forced/defaulted together)."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict) or set(raw) - set(SCOPE_CONDITION_KEYS):
        raise Hold('scope_conditions_malformed')
    out = {k: raw.get(k) for k in SCOPE_CONDITION_KEYS}
    if out['grade'] is not None and not (isinstance(out['grade'], str) and 0 < len(out['grade']) <= 16):
        raise Hold('scope_grade_malformed')
    for k in ('max_credits', 'min_life_s'):
        if out[k] is not None and not (type(out[k]) is int and 0 < out[k] <= (MAX_CREDITS if k == 'max_credits'
                                                                                  else 10 ** 9)):
            raise Hold('scope_' + k + '_malformed')
    return out


def scope_quote_problem(conditions, quote, now=None):
    """Explicit conditions only, each verified against the ACTUAL official quote (grade, total, expires_at)."""
    now = time.time() if now is None else now
    c = scope_conditions(conditions)
    if not isinstance(quote, dict):
        return 'quote_missing'
    if c['grade'] is not None and quote.get('grade') != c['grade']:
        return 'grade_mismatch'
    if c['max_credits'] is not None and not (type(quote.get('total')) is int and quote['total'] <= c['max_credits']):
        return 'over_max_credits'
    if c['min_life_s'] is not None:
        e = _num(quote.get('expires_at'))
        if e is None or e - now < c['min_life_s']:
            return 'life_insufficient_or_unverified'
    return None


def customer_funds_problem(args):
    """No customer payment/order can trigger or fund a scope restock."""
    if not isinstance(args, dict):
        return 'args_malformed'
    bad = sorted(CUSTOMER_FUND_KEYS & set(args))
    return ('customer_funds_trigger:' + ','.join(bad)) if bad else None


def scope_eligible(sku, amendment_skus):
    """The original 3-SKU ELIGIBLE_SKUS are unchanged; the scope route admits ONLY SKUs the server recorded in the
    owner amendment (never a caller list)."""
    return isinstance(sku, str) and sku not in ELIGIBLE_SKUS and isinstance(amendment_skus, frozenset) \
        and sku in amendment_skus
