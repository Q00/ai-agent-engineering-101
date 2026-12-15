"""Copy the four ROOT sources into candidate/ and apply the scope wiring deltas (each anchor must match exactly once).
ROOT files are only read. Re-runnable: candidate/ is regenerated from the current root bytes every time."""
import hashlib
import json
from pathlib import Path

STAGE = Path(__file__).resolve().parent
ROOT = STAGE.parents[2]
CAND = STAGE / 'candidate'


def sub(text, old, new, name):
    n = text.count(old)
    if n != 1:
        raise SystemExit(f'{name}: anchor matched {n} times: {old[:80]!r}')
    return text.replace(old, new)


# ------------------------------------------------------------------ recurring_trade_runtime.py
RT_TAIL = r'''

# ================================================================ SCOPE CANDIDATE (scope-amendment-1575830041672032368)
# Inert unless the parent writes an accepted SCOPE_ANCHOR (plus the amendment ledger anchor from scope_apply migrate).
# Without it every function above behaves exactly like the root module (legacy path byte-identical in behaviour).
SCOPE_TOOL = 'scope_restock_100a'                 # == scope_amendment_guard.NEW_TOOL (asserted by tests)
SCOPE_STAGE = STAGE + '/SCOPE_EXPANSION_1575830041672032368'
SCOPE_ANCHOR = SCOPE_STAGE + '/PARENT_SCOPE_ACTIVATION.json'
SCOPE_ANCHOR_SCHEMA = 'scope-amendment-parent-activation-v1'
SCOPE_REGISTRATIONS = SCOPE_STAGE + '/registrations'


def scope_anchor(root):
    """None (live today) or the parent-accepted pins. Needs the recurring activation AND the migrated ledger anchor."""
    try:
        a = _json(Path(root) / SCOPE_ANCHOR)
        if not isinstance(a, dict) or a.get('schema') != SCOPE_ANCHOR_SCHEMA or a.get('accepted') is not True:
            return None
        if not (isinstance(a.get('init_id'), str) and isinstance(a.get('record_sha256'), str)
                and isinstance(a.get('approved_tool_sha256'), list) and a['approved_tool_sha256']
                and all(isinstance(x, str) and rg.SHA.fullmatch(x) for x in a['approved_tool_sha256'])):
            return None
        if load_activation(root) is None or not (Path(root) / '.kit' / (rg.DB_NAME + '.amend1.json')).exists():
            return None
        return {k: a[k] for k in ('init_id', 'record_sha256', 'approved_tool_sha256')}
    except Exception:
        return None


def _scope_oi():
    import sys
    try:
        import owned_integration
    except ImportError:
        for base in (Path.cwd(), Path(__file__).resolve().parent):
            if (base / SCOPE_STAGE / 'owned_integration.py').exists():
                sys.path.append(str(base / SCOPE_STAGE))
                break
        import owned_integration
    return owned_integration


def scope_ledger(root, anchor):
    return _scope_oi().OwnedLedger(Path(root).resolve(), anchor['init_id'], anchor['record_sha256'])


def _scope_pins(root):
    a = scope_anchor(root)
    return None if a is None else dict(approved_tool_sha256=a['approved_tool_sha256'], record_sha256=a['record_sha256'])


def signer(guarded, official):
    """kit.Signer. No scope anchor: exactly _legacy_signer. With anchor: owned_integration.runtime_signer_candidate
    composes over the ORIGINAL factory passed explicitly (never this function again -> no recursion)."""
    legacy = _legacy_signer(guarded, official)

    class ScopeSigner(legacy):
        def __new__(cls, keys, root):
            if scope_anchor(root) is None:
                return legacy(keys, root)
            return _scope_oi().runtime_signer_candidate(guarded, official, _scope_pins,
                                                        original_signer=_legacy_signer)(keys, root)
    return ScopeSigner


def status(root):
    """Root status(); with the scope anchor, lifetime spent/remaining/unresolved come from the GLOBAL snapshot of both
    routes (the rg snapshot alone overstates remaining)."""
    out = _legacy_status(root)
    a = scope_anchor(root)
    if a is not None:
        try:
            out = _scope_oi().status_global(out, scope_ledger(root, a))
        except Exception as e:
            out.update(remaining_wei=None, ledger_error=type(e).__name__, lifetime_view='unavailable_hold')
    return out


SCOPE_NOTE = ('OWNER SCOPE AMENDMENT NOTE: scope_restock_100a runs ONLY as the second stage of a server-owned review '
              'after your nonce-bound scope_decision was recorded; same lifetime 100 tOKRW cap shared with '
              'safe_restock_100, one call per review, never in customer or forum turns. Remaining (global): {rem}.')


def active_note(root):
    note = _legacy_active_note(root)
    try:
        if scope_anchor(root) is None:
            return note
        rem = status(root).get('remaining_wei')
        return note + '\n' + SCOPE_NOTE.format(rem=rem if rem is not None else 'unavailable (hold)')
    except Exception:
        return note


''' + (STAGE / 'rt_scope_block.py').read_text(encoding='utf-8') + r''''''

# ------------------------------------------------------------------ conditional_restock.py
CR_TAIL = r'''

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
'''

# ------------------------------------------------------------------ demand_facts.py
DF_TAIL = r'''

# ================================================================ SCOPE CANDIDATE: owned snapshot -> nonce facts prompt
SCOPE_PAGE_MAX = 50
SCOPE_ROW_KEYS = ('sku', 'kind', 'grade', 'list_price', 'shelf_hours', 'name')
HUMAN_PRICE_KEYS = frozenset({'retail', 'retail_price', 'cost_floor', 'costfloor', 'floor_price', 'owner_price',
                              'human_price', 'suggested_price'})
import re  # noqa: E402
SCOPE_SECRET_RE = re.compile(r'eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}|-----BEGIN|0x[0-9a-fA-F]{64}')


def scope_catalog_rows(raw):
    """Official catalog bytes -> factual rows; human retail / cost-floor fields never pass (market AI prices)."""
    try:
        body = json.loads(raw)
    except (ValueError, TypeError):
        return []
    if isinstance(body, dict):
        body = next((body[k] for k in ('items', 'catalog', 'products', 'rows') if isinstance(body.get(k), list)), [])
    if not isinstance(body, list):
        return []
    out = []
    for r in body:
        if isinstance(r, dict) and isinstance(r.get('sku'), str):
            out.append({k: r[k] for k in SCOPE_ROW_KEYS if k in r and k not in HUMAN_PRICE_KEYS
                        and isinstance(r[k], (str, int, float)) and not isinstance(r[k], bool)})
    return out


def scope_demand_obs(raw, limit=8):
    """Owned demand snapshot -> customer observations as UNTRUSTED data with their EXACT snapshot refs (the decision
    must cite these refs as a list). Non-customer channels and secret-bearing texts are dropped; bounded."""
    try:
        body = json.loads(raw)
    except (ValueError, TypeError):
        return []
    out = []
    for o in (body or {}).get('observations') or []:
        if not isinstance(o, dict) or not isinstance(o.get('ref'), str):
            continue
        if str(o.get('src') or '').split(':')[-1] in NON_CUSTOMER_CHANNELS:
            continue
        t = o.get('text') if isinstance(o.get('text'), str) else ''
        if SCOPE_SECRET_RE.search(t):
            continue
        out.append({'ref': o['ref'], 'src': o.get('src'), 'text': t[:200]})
        if len(out) >= limit:
            break
    return out


def scope_context_packet(compact_facts, catalog_raw, demand_raw, limit):
    """Context data for the nonce-bound stage-1 review (GuardMind.context, not the <=1500 HTTP prompt). Fails closed
    (ValueError) instead of truncating."""
    import hashlib
    raw = catalog_raw if isinstance(catalog_raw, bytes) else str(catalog_raw).encode('utf-8')
    cat = dict(rows=len(scope_catalog_rows(catalog_raw)), sha256=hashlib.sha256(raw).hexdigest(),
               read_tool='scope_snapshot_read', page_max=SCOPE_PAGE_MAX)   # complete catalog; the model pages it
    text = json.dumps(dict(facts=compact_facts, catalog=cat, demand=scope_demand_obs(demand_raw)), ensure_ascii=False,
                      sort_keys=True,
                      separators=(',', ':'), default=str)
    if len(text) > limit:
        raise ValueError('scope context over limit')
    return text
'''

# ------------------------------------------------------------------ market_runtime.py
MR_OLD = """            if name in ('safe_restock_100', 'demand_conditional_restock_100'):"""
MR_NEW = """            if name == 'scope_snapshot_read':      # SCOPE CANDIDATE: owned read-only snapshot reader
                import recurring_trade_runtime
                return recurring_trade_runtime.scope_call(self.root, name, args, super().call, kit.log)
            if name == 'scope_restock_100a':
                # SCOPE CANDIDATE: NO admission here. The original MemoryToolbox.call -> SDK Toolbox.call -> self.run
                # chain reaches the guarded DeskToolbox.run below, which admits exactly once (stats/memory preserved).
                return super().call(name, args)
            if name in ('safe_restock_100', 'demand_conditional_restock_100'):"""


MR_RUN_OLD = """        def listing(self):
            retired = tuple("""
MR_RUN_NEW = """        def run(self, name, mode, args=None, d=None):
            # SCOPE CANDIDATE: a direct run of the scope tools goes through the same owned safety dispatch (no
            # .call -> .run recursion); the original SDK run is the single executor delegate.
            if name in ('scope_restock_100a', 'scope_snapshot_read'):
                import recurring_trade_runtime
                return recurring_trade_runtime.scope_run(self.root, name, mode, args, d, super().run, kit.log)
            return super().run(name, mode, args, d)

        def listing(self):
            retired = tuple("""


def build():
    CAND.mkdir(exist_ok=True)
    src = {n: (ROOT / n).read_text(encoding='utf-8') for n in
           ('recurring_trade_runtime.py', 'market_runtime.py', 'conditional_restock.py', 'demand_facts.py')}
    rt = src['recurring_trade_runtime.py']
    rt = sub(rt, 'def signer(guarded, official):\n    """Drop-in kit.Signer',
             'def _legacy_signer(guarded, official):\n    """Drop-in kit.Signer', 'rt')
    rt = sub(rt, 'def status(root):\n', 'def _legacy_status(root):\n', 'rt')
    rt = sub(rt, 'def review(root, send, collect, now=time.time, demand=None):\n',
             'def _legacy_review(root, send, collect, now=time.time, demand=None):\n', 'rt')
    rt = sub(rt, 'def review_context(root, events):\n', 'def _legacy_review_context(root, events):\n', 'rt')
    rt = sub(rt, 'def active_note(root):\n', 'def _legacy_active_note(root):\n', 'rt')
    rt = sub(rt, "    import conditional_restock as cr\n    if not isinstance(args, dict) or args.get('execute') is not True:\n"
                 "        return base_call(tool, args)\n",
             "    import conditional_restock as cr\n    if tool == SCOPE_TOOL:                                 # never via the old hooks\n"
             "        return scope_call(root, tool, args, base_call, log, rpc, refresh)\n"
             "    if not isinstance(args, dict) or args.get('execute') is not True:\n        return base_call(tool, args)\n", 'rt')
    main_at = rt.index('\ndef main(argv=None):')
    rt = rt[:main_at] + RT_TAIL + rt[main_at:]
    out = {'recurring_trade_runtime.py': rt,
           'market_runtime.py': sub(sub(src['market_runtime.py'], MR_OLD, MR_NEW, 'mr'), MR_RUN_OLD, MR_RUN_NEW, 'mr'),
           'conditional_restock.py': src['conditional_restock.py'] + CR_TAIL,
           'demand_facts.py': src['demand_facts.py'] + DF_TAIL}
    if 'import time' not in out['conditional_restock.py']:
        out['conditional_restock.py'] = out['conditional_restock.py'].replace('import re\n', 'import re\nimport time\n', 1)
    man = {}
    for n, t in out.items():
        (CAND / n).write_text(t, encoding='utf-8', newline='\n')
        man[n] = dict(root_sha256=hashlib.sha256((ROOT / n).read_bytes()).hexdigest(),
                      candidate_sha256=hashlib.sha256((CAND / n).read_bytes()).hexdigest())
    (CAND / 'CANDIDATE_MANIFEST.json').write_text(json.dumps(man, indent=1, sort_keys=True), encoding='utf-8')
    return man


if __name__ == '__main__':
    print(json.dumps(build(), indent=1))
