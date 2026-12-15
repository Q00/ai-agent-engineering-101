"""Owned plumbing for the single inside-call conditional procurement (demand_conditional_restock_100).
Engineering only: no price, SKU or demand interpretation lives here. The market model chooses demand_match; this
module (1) rejects it before any quote unless it references transported customer demand and carries every required
condition, (2) writes the one-shot demand ticket the official forged executor compares against THE SAME official 402
quote it pays, (3) routes that tool's kit.pay through the unchanged RecurringLedger admission (never a wallet-grant
bypass), and (4) after the call proves validated_execute_quote_id == paid_quote_id == confirmed_quote_id, else HALT.

Ticket contract (demand-ticket-v1, file evaluation/recurring-trade-100/demand_tickets/current.json, bytes are the
canonical JSON = json.dumps(t, sort_keys=True, separators=(',',':'), ensure_ascii=False)):
  keys exactly {schema, mandate_id, cycle_id, sku, prior_settlement, grade, max_credits, min_life_s, issued_at,
  not_after}; issued_at <= now <= not_after <= issued_at + 120; ints are real ints (no bool); grade non-empty str.
Executor contract (requested from the official forge, verified by tests, never assumed): before the preintent it
writes restock_records/demand_validation_<cycle_id>.json (x mode) {quote_id, unit, total, ticket_sha256,
validated_at} from the native 402 body, then the native path writes the preintent, pays and confirms that same qid."""
import hashlib
import json
import os
import re
import time
from pathlib import Path

import recurring_trade_guard as rg

NEW_TOOL = 'demand_conditional_restock_100'
STAGE = 'evaluation/recurring-trade-100'
TICKET_DIR = STAGE + '/demand_tickets'
TICKET = TICKET_DIR + '/current.json'
TICKET_SCHEMA = 'demand-ticket-v1'
TICKET_TTL = 120
TICKET_KEYS = frozenset({'schema', 'mandate_id', 'cycle_id', 'sku', 'prior_settlement', 'grade', 'max_credits',
                         'min_life_s', 'issued_at', 'not_after'})
VALIDATION_KEYS = frozenset({'quote_id', 'unit', 'total', 'ticket_sha256', 'validated_at'})
MAX_CREDITS = rg.CAP_WEI // rg.CREDIT_WEI          # 100 tOKRW all-in == 100000 credits; never widened
HALT_GLOB = 'HALT_*.json'


class Hold(Exception):
    pass


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def _int(v, minimum):
    return type(v) is int and v >= minimum


def halted(root):
    d = Path(root) / TICKET_DIR
    return sorted(p.name for p in d.glob(HALT_GLOB)) if d.is_dir() else []


def ticket_problem(t, now=None):
    """Owned mirror of the ticket schema, used only to refuse writing a malformed ticket (reject-only)."""
    now = time.time() if now is None else now
    if not isinstance(t, dict) or frozenset(t) != TICKET_KEYS:
        return 'ticket_schema'
    if t['schema'] != TICKET_SCHEMA or t['mandate_id'] != rg.MANDATE_ID or t['sku'] not in rg.ELIGIBLE_SKUS:
        return 'ticket_scope'
    if not isinstance(t['cycle_id'], str) or not re.fullmatch(re.escape(t['sku']) + r'\.c[1-9][0-9]*', t['cycle_id']):
        return 'ticket_cycle'
    if not (isinstance(t['grade'], str) and 0 < len(t['grade']) <= 4):
        return 'ticket_grade'
    if not _int(t['max_credits'], 1) or t['max_credits'] > MAX_CREDITS or not _int(t['min_life_s'], 0):
        return 'ticket_limits'
    if not _int(t['issued_at'], 1) or not _int(t['not_after'], 1) \
            or not t['issued_at'] <= now <= t['not_after'] <= t['issued_at'] + TICKET_TTL:
        return 'ticket_time'
    return None


def build_ticket(args, dm, lease_demand, cycle_id, now=None):
    """Reject-only. dm is the model's demand_match; every condition (grade, max_credits, min_life_s) is REQUIRED here:
    a missing grade/expiry/budget condition cannot be compared with the quote, so it is a refusal, not a wildcard."""
    import demand_facts
    now = int(time.time() if now is None else now)
    why = demand_facts.validate_demand_match(dm, args, lease_demand, None, None, None, now)
    if why != 'quote_binding_unavailable':           # all pre-quote checks passed only when the binding is the gap
        raise Hold(why or 'demand_validator_unexpected')
    if dm['grade'] is None or dm['max_credits'] is None or dm['min_life_s'] is None:
        raise Hold('demand_condition_required')
    t = {'schema': TICKET_SCHEMA, 'mandate_id': rg.MANDATE_ID, 'cycle_id': cycle_id, 'sku': args['sku'],
         'prior_settlement': args.get('prior_settlement'), 'grade': dm['grade'], 'max_credits': dm['max_credits'],
         'min_life_s': dm['min_life_s'], 'issued_at': now, 'not_after': now + TICKET_TTL}
    why = ticket_problem(t, now)
    if why:
        raise Hold(why)
    return t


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
    """After a SETTLED result: validated_execute_quote_id (executor validation record, written before the preintent)
    == preintent quote_id == ledger admitted quote_id (what was signed) == result quote_id (the qid POSTed to confirm).
    Returns the proof dict; any mismatch writes HALT (blocks every later ticket) and raises Hold."""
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
    if not isinstance(result.get('unit'), dict) or result.get('credits') != v.get('total') \
            or pre.credits != v.get('total'):
        bad('validated_total_mismatch', ids=ids)
    return dict(ids, same_quote=True, ticket_sha256=ticket_sha, tx_hash=result.get('tx_hash'))


def conditional_signer(recurring, official, approved_logic_sha256, unit_settled):
    """Adds the NEW_TOOL pay route to an existing rg.recurring_signer class: identical RecurringLedger.sign admission
    (pre-cycle intent file == tx, 1 per review slot, lifetime cap, quote reuse, nonce replay, UNKNOWN hold), keyed by
    the server-side cap tool + logic.py hash recorded at grant time. In conditional mode the old safe_restock_100
    executor can no longer pay (its call path has no same-quote demand check)."""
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
