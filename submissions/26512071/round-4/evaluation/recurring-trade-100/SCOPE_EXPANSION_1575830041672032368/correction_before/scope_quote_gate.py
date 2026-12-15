"""Stdlib-only reject-only quote gate for the scope amendment route (no imports beyond stdlib: the official
forge_runner runs a tool as `python -I` with only the tool dir on sys.path, so the generated scope_restock_100a wrapper
execs these exact SHA-pinned bytes). Never HTTP, never pay, never price: it compares the market AI's decision with the
SAME authenticated native quote variables that pay uses. Constants equal recurring_trade_guard's (asserted by tests)."""
import math
import re
import time

CREDIT_WEI = 10**15
CAP_WEI = 100 * 10**18
QUOTE_TTL = 120
UNIT_RE = re.compile(r'u-[A-Za-z0-9]{1,62}')


def quote_gate(dm, u, total, qid, deadline, gas_reserve_credits, now=None):
    """Reject-only, on the SAME authenticated native quote that pay uses (u, total, qid, deadline). Explicit
    conditions must match; omitted (null) conditions are not invented. Positive net after the native fee formula
    (ceil(1% resale) + 210) and the gas reserve; total already includes goods + storage + mandatory fees."""
    now = time.time() if now is None else now
    if not isinstance(u, dict) or u.get('sku') != dm.get('sku') or not isinstance(u.get('unit'), str) \
            or not UNIT_RE.fullmatch(u['unit']):
        return 'quote_unit_mismatch'
    g, mc, ml, er = dm['grade'], dm['max_credits'], dm['min_life_s'], dm['resale_credits']
    if g is not None:
        if not (isinstance(u.get('grade'), str) and u['grade']):
            return 'grade_unconfirmed'                    # explicit condition cannot be verified => refuse
        if u['grade'] != g:
            return 'grade_mismatch'
    kind, exp = u.get('kind'), u.get('expires_at')
    if kind == 'food':
        if type(exp) not in (int, float) or isinstance(exp, bool) or not math.isfinite(exp) or exp <= now:
            return 'expiry_malformed_or_expired'
        if ml is not None and exp - now < ml:
            return 'remaining_life_short'
    elif not (isinstance(kind, str) and kind):
        return 'kind_unknown'
    if type(total) is not int or total <= 0 or type(er) is not int or er <= 0:
        return 'quote_total_malformed'
    if total * CREDIT_WEI > CAP_WEI:
        return 'over_lifetime_cap'
    if mc is not None and (total > mc or er > mc):
        return 'over_customer_budget'
    if type(gas_reserve_credits) is not int or gas_reserve_credits < 0:
        return 'gas_reserve_malformed'
    if er - total - gas_reserve_credits - (math.ceil(er / 100) + 210) <= 0:
        return 'non_positive_net_or_below_cost'
    if not (isinstance(qid, str) and 0 < len(qid) <= 128):
        return 'quote_id_malformed'
    if type(deadline) is not int or not now < deadline <= now + QUOTE_TTL:
        return 'quote_deadline_invalid'
    return None
