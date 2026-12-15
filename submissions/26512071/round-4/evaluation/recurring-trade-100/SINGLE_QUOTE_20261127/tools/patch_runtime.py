from pathlib import Path
p = Path(__file__).resolve().parents[1] / 'candidate/recurring_trade_runtime.py'
s = p.read_text(encoding='utf-8')
R = [
("""              and a['market_runtime_sha256'] == _sha(root / 'market_runtime.py')
""", """              and a['market_runtime_sha256'] == _sha(root / 'market_runtime.py')
              and isinstance(a['conditional_sha256'], str)                  # inside-call same-quote plumbing pinned
              and a['conditional_sha256'] == _sha(root / 'conditional_restock.py')
              and isinstance(a['conditional_logic_sha256'], list) and a['conditional_logic_sha256']
              and all(isinstance(h, str) and rg.SHA.fullmatch(h) for h in a['conditional_logic_sha256'])
"""),
("""            return rg.recurring_signer(base_signer_class(root, guarded, official), official, frozenset(act['executor_logic_sha256']), act['init_id'],
                                       lambda s, c, p: unit_settled(root, s, c, p))(keys, root)""",
"""            import conditional_restock as cr
            us = lambda s, c, p: unit_settled(root, s, c, p)
            base = rg.recurring_signer(base_signer_class(root, guarded, official), official,
                                       frozenset(act['executor_logic_sha256']), act['init_id'], us)
            return cr.conditional_signer(base, official, frozenset(act['conditional_logic_sha256']), us)(keys, root)"""),
("""    if not _lease_ok(root):
        raise Refused('no_active_review_lease')
""", """    if not _lease_ok(root):
        raise Refused('no_active_review_lease')
    import conditional_restock as cr
    if cr.halted(root):                                    # a past same-quote proof failed: nothing until parent clears
        raise Refused('same_quote_proof_halt')
"""),
("""def call_hook(root, args, base_call, log, rpc=None, refresh=None):
    \"\"\"market_runtime DeskToolbox.call branch for safe_restock_100. Non-execute calls pass through untouched.\"\"\"
    if not isinstance(args, dict) or args.get('execute') is not True:
        return base_call(rg.TOOL, args)
""", """def call_hook(root, args, base_call, log, rpc=None, refresh=None, tool=rg.TOOL):
    \"\"\"market_runtime DeskToolbox.call branch for safe_restock_100 / demand_conditional_restock_100. Non-execute calls
    pass through untouched; an execute of the old tool is refused (no same-quote demand check on its path).\"\"\"
    import conditional_restock as cr
    if not isinstance(args, dict) or args.get('execute') is not True:
        return base_call(tool, args)
    if tool == cr.NEW_TOOL:
        return conditional_call(root, args, base_call, log, rpc, refresh)
    return {'ok': False, 'error': 'recurring_precheck:conditional_mode_requires_' + cr.NEW_TOOL}


def conditional_call(root, args, base_call, log, rpc=None, refresh=None):
    \"\"\"One inside-call decision: owned precheck + reject-only demand ticket, then the official executor validates the
    SAME official quote it pays; afterwards validated == paid == confirmed quote id is proven or HALT.\"\"\"
    import conditional_restock as cr
    try:
        cycle_id = precheck(root, args)
    except Refused as e:
        return {'ok': False, 'error': 'recurring_precheck:' + str(e)}
    except Exception as e:
        return {'ok': False, 'error': 'recurring_precheck_unavailable:' + type(e).__name__}
    lease = _json(Path(root) / LEASE) or {}
    try:
        t = cr.build_ticket(args, args.get('demand_match'), lease.get('demand_first'), cycle_id)
        sha = cr.write_ticket(root, t)
    except cr.Hold as e:
        _note(root, {'cycle_id': cycle_id, 'demand_refused': str(e)})
        return {'ok': False, 'error': 'recurring_demand:' + str(e)}
    try:
        out = base_call(cr.NEW_TOOL, {k: v for k, v in args.items() if k != 'demand_match'})
    finally:
        cr.retire_ticket(root, t, sha)
    r = out.get('result', out) if isinstance(out, dict) else None
    _note(root, {'cycle_id': cycle_id, 'ticket_sha256': sha, 'tool_result': _public(r)})
    if not (isinstance(r, dict) and r.get('state') == 'SETTLED'):
        return out
    try:
        proof = cr.same_quote_proof(root, cycle_id, r, sha)
    except cr.Hold as e:
        log(f'[recurring] same-quote proof failed {e}')
        return dict(out, same_quote_proof={'same_quote': False, 'halt': str(e)})
    out = dict(out, same_quote_proof=proof)
    try:
        if rpc is None:
            import maroo
            rpc = maroo.rpc
        b = integrate(root, cycle_id, base_call, rpc, refresh=refresh)
        out = dict(out, recurring_integration={k: b.get(k) for k in ('status', 'sku', 'unit', 'price', 'published')})
    except Exception as e:
        log(f'[recurring] post-confirm integration failed {type(e).__name__}')
        out = dict(out, recurring_integration={'status': 'failed', 'error': type(e).__name__})
    return out


def _legacy_call_hook(root, args, base_call, log, rpc=None, refresh=None):
    \"\"\"Previous demand-first reject-only path (kept verbatim for reference; no longer dispatched).\"\"\"
    if not isinstance(args, dict) or args.get('execute') is not True:
        return base_call(rg.TOOL, args)
"""),
]
for a, b in R:
    assert s.count(a) == 1, a[:60]
    s = s.replace(a, b)
p.write_text(s, encoding='utf-8', newline='')
print('patched')
