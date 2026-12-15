# ---------------------------------------------------------------- reject-only validator
def _inventory_ok(inv, now):
    """Concrete schema only: list of {'sku','unit'} dicts, or {'captured_at': fresh, 'units': [...]}; else None."""
    if isinstance(inv, dict):
        if set(inv) != {'captured_at', 'units'} or not _fin(inv['captured_at']) or inv['captured_at'] > now \
                or now - inv['captured_at'] > QUOTE_MAX_AGE:
            return None
        inv = inv['units']
    if not isinstance(inv, list):
        return None
    for u in inv:
        if not (isinstance(u, dict) and set(u) == UNIT_KEYS and all(isinstance(u[k], str) and u[k] for k in UNIT_KEYS)):
            return None
    return inv


def _quote_problem(q, args, sku, now):
    if not isinstance(q, dict) or set(q) != Q_KEYS:
        return 'quote_schema_invalid'
    if q['authenticated'] is not True:
        return 'quote_not_authenticated'
    if not isinstance(q['quote_id'], str) or not q['quote_id'] or args.get('quote_id') != q['quote_id']:
        return 'quote_not_bound'
    if q['sku'] != sku:
        return 'quote_sku_mismatch'
    if not isinstance(q['grade'], str) or not q['grade']:
        return 'quote_lacks_grade'
    if not all(_fin(q[k]) for k in ('quoted_at', 'quote_expires_at', 'expires_at')):
        return 'quote_time_invalid'
    if q['quoted_at'] > now:
        return 'quote_from_future'
    if now - q['quoted_at'] > QUOTE_MAX_AGE:
        return 'stale_quote'
    if q['quote_expires_at'] <= now:
        return 'quote_deadline_passed'
    if q['expires_at'] <= now:
        return 'product_expired'
    if type(q['credits']) is not int or q['credits'] <= 0:
        return 'quote_credits_invalid'
    return None


def validate_demand_match(dm, args, lease_demand, quote_facts=None, inventory=None, ledger_state=None, now=None):
    """Returns None (no objection) or a refusal reason; fail closed on anything missing/malformed. Model assertions are
    references, never facts. quote_facts/inventory must come from an authenticated read of the SAME quote the execute
    pays. The native safe_restock_100 quote has no grade/expiry and execute=true pays a different fresh quote, so the
    production hook passes quote_facts=None and EVERY demand execute is held (conditions or not) until a separately
    reviewed bridge exists (NEXT_GATE)."""
    now = time.time() if now is None else now
    if not isinstance(dm, dict):
        return 'demand_match_required'
    if set(dm) - DM_KEYS:
        return 'model_asserted_fields_not_accepted'
    if set(dm) != DM_KEYS:
        return 'demand_match_incomplete'
    if (not isinstance(lease_demand, dict) or not isinstance(lease_demand.get('ids'), dict)
            or not isinstance(lease_demand.get('prior'), dict)):
        return 'no_transported_demand'
    args = args if isinstance(args, dict) else {}
    obs = dm['obs']
    if (not isinstance(obs, list) or not obs or not all(isinstance(o, str) for o in obs)
            or any(o not in lease_demand['ids'] for o in obs)):
        return 'unknown_observation'
    sku = args.get('sku')
    if dm['sku'] != sku or sku not in rg.ELIGIBLE_SKUS:
        return 'sku_mismatch_no_substitute'
    if args.get('prior_settlement') != lease_demand['prior'].get(sku):  # exact bytes; malformed IDs never corrected
        return 'prior_proof_mismatch'
    g, mc, ml = dm['grade'], dm['max_credits'], dm['min_life_s']
    if ((g is not None and not (isinstance(g, str) and 0 < len(g) <= 4))
            or (mc is not None and not (type(mc) is int and mc > 0))
            or (ml is not None and not (type(ml) is int and ml >= 0))):
        return 'malformed_condition'
    if quote_facts is None:
        return 'quote_binding_unavailable'                       # all-null conditions never bypass binding
    if ledger_state != 'CLEAR':
        return 'ledger_not_clear_hold'
    why = _quote_problem(quote_facts, args, sku, now)
    if why:
        return why
    inv = _inventory_ok(inventory, now)
    if inv is None:
        return 'current_inventory_unknown_or_malformed'
    if any(u['sku'] == sku for u in inv):
        return 'stock_held'
    q = quote_facts
    if g is not None and q['grade'] != g:
        return 'grade_mismatch'
    if mc is not None and q['credits'] > mc:
        return 'over_budget'
    if ml is not None and q['expires_at'] - now < ml:
        return 'remaining_life_short'
    return None
