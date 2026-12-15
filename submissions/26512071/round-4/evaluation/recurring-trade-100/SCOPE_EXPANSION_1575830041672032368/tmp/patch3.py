from pathlib import Path
p = Path(__file__).resolve().parents[1] / 'scope_routing.py'
s = p.read_text(encoding='utf-8')
a = s[s.index('def precheck('):s.index('from scope_quote_gate import')]
b = '''def precheck(root, ledger, args, now=None):
    """Candidate amend-route precheck (before the executor; never consumes capacity). Raises sa.GuardRejected.
    The decision is NOT caller input: args names a market_decisions row (id + sha) that the ledger re-verifies with
    its catalog/demand snapshots. A caller-supplied demand_match is only compared, never trusted."""
    now = time.time() if now is None else now
    if dependency_problems(root):
        raise sa.GuardRejected('dependency_drift_hold')
    g = ledger.global_snapshot()                          # BOTH routes (corrects rg.snapshot's single-table view)
    if g['revoked']:
        raise sa.GuardRejected('amendment_revoked')
    if g['unresolved']:
        raise sa.GuardRejected('unresolved_payment_hold')
    if g['remaining_wei'] <= 0:
        raise sa.GuardRejected('no_remaining_lifetime')
    # Two distinct checks: a different UTC slot does NOT imply >= 1800 s (1799 -> 1801 crosses a slot in 2 s), so the
    # elapsed spacing over both routes' created timestamps is checked separately (SQLite triggers enforce both too).
    if g['last_created'] is not None and now < g['last_created']:
        raise sa.GuardRejected('clock_regression')
    if g['last_created'] is not None and now - g['last_created'] < rg.REVIEW_SECONDS:
        raise sa.GuardRejected('review_spacing_under_1800s')
    if any(i['review_slot'] == int(now // rg.REVIEW_SECONDS) for i in g['intents']):
        raise sa.GuardRejected('review_window_used')
    if not isinstance(args, dict):
        raise sa.GuardRejected('market_decision_required')
    d, catalog, demand_snapshot = ledger.read_decision(args.get('market_decision_id'),
                                                       args.get('market_decision_sha256'), now)
    dm = dict(obs=d['obs'], sku=d['sku'], resale_credits=d['resale_credits'], **d['conditions'])
    if 'demand_match' in args and args['demand_match'] != dm:
        raise sa.GuardRejected('demand_match_not_the_market_decision')
    why = demand_match_problem(dm, demand_snapshot, catalog, now)
    if why:
        raise sa.GuardRejected(why)
    row = next(x for x in catalog if isinstance(x, dict) and x.get('sku') == dm['sku'])
    holds = checkout_readiness(root, dm['sku'], row)
    if holds:
        raise sa.GuardRejected('HOLD:' + ','.join(holds))
    unsold = [i for i in g['intents'] if i['sku'] == dm['sku']]
    if unsold and args.get('prior_settlement') is None:
        raise sa.GuardRejected('prior_unit_not_proven_sold')      # per-SKU unsold <= 1 (guard re-checks with proof)
    return f"{dm['sku']}.c{len(unsold) + 1}", dm


'''
s = s.replace(a, b)
s = s.replace("""Ownership: the market AI interprets demand, chooses the exact catalog SKU and the resale price.""",
"""Ownership: the market AI interprets demand, chooses the exact catalog SKU and the resale price; its decision reaches
engineering ONLY as an immutable market_decisions row (scope_amendment_guard). PRODUCTION STATUS: that row's official
writer is an inert seam (fails closed) until the owned runtime integration exists, so this route cannot trade today.""")
s = s.replace("""  - demand_match not bound to transported source observation ids""",
"""  - no bound market-AI decision, or a decision whose SKU/snapshots/obs/conditions differ from the preintent
  - demand_match not bound to transported source observation ids""")
p.write_text(s, encoding='utf-8')
print('ok')
