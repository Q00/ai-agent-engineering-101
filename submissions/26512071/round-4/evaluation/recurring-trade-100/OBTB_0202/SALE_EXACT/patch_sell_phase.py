"""One-shot exact patch of sell_phase.py (applied once by the author; kept as an audit record)."""
from pathlib import Path

p = Path(__file__).resolve().parents[1] / 'sell_phase.py'
s = p.read_text(encoding='utf-8')


def rep(a, b):
    global s
    assert s.count(a) == 1, a[:70]
    s = s.replace(a, b)


rep("ACQUISITION_WORDS = (", """REGISTRY_REL = 'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'
PROPOSAL_REL = 'adaptive_price_proposal.json'
SALE_TOOL = 'generic_sku_checkout'
ACQUISITION_WORDS = (""")
i, j = s.index('def _check_unit('), s.index("    x = u.get('expires_at')")
s = s[:i] + '''def exact_cost_credits(b):
    """Exact actual unit cost from the registry's confirmed acquisition facts (value_wei / credit_wei); None when the
    registry has no exact facts for this SKU (estimates such as all_in_cost_credits alone are never enough)."""
    a = b.get('acquisition_wei') if isinstance(b, dict) else None
    try:
        v, c = a['value_wei'], a['credit_wei']
        if type(v) is int and type(c) is int and c > 0 and v > 0 and v % c == 0 and a.get('tx_hash') \\
                and a.get('quote_id'):
            return v // c
    except (TypeError, KeyError):
        pass
    return None


def _check_unit(sku, b, units, now, market_address):
    m = [u for u in units if u.get('sku') == sku]
    u = next((x for x in m if x.get('unit') == b.get('unit')), None)
    if u is None:
        raise Refuse('unit_not_in_inventory' if not m else 'unit_mismatch_registry')
    k = b.get('kind')
    if u.get('kind', k) != k:
        raise Refuse('kind_mismatch')
    import owner_batch as ob   # exact market_kit.check_accept rule: maroo.verify(market, sig, canon(cert)) + binding
    bad = ob.hold_cert_problem(u, sku, k, market_address)
    if bad:
        raise Refuse(bad)
    g = u.get('grade')
    if g not in ('A', 'B', 'C'):
        raise Refuse('grade_rejected')
    want = exact_cost_credits(b)
    if want is None:
        raise Refuse('no_exact_acquisition_facts')
    cost = u.get('cost')
    if type(cost) not in (int, float) or not math.isfinite(cost):
        raise Refuse('cost_missing')
    if cost != want:
        raise Refuse('cost_not_exact')
''' + s[j:]
rep('''    if cc.get('expires_at', x) != x:
        raise Refuse('expiry_mismatch')
    if 'cost' in u and u['cost'] is not None and not (type(u['cost']) in (int, float) and
                                                       u['cost'] <= b.get('all_in_cost_credits', -1)):
        raise Refuse('cost_mismatch')
    return u''', '''    return u''')
rep('def admit(root, approval, snapshot, now=None, consumed=(), reader=None):',
    'def admit(root, approval, snapshot, now=None, consumed=(), reader=None, market_address=None):')
rep('''        state, floor_price = reader or native_reader(root)
''', '''        state, floor_price = reader or native_reader(root)
        if market_address is None:
            import checkout_closure as cc   # read-only live finance snapshot lookup
            market_address = cc.market_address(root)
        registry = json.loads((Path(root) / REGISTRY_REL).read_text(encoding='utf-8'))['checkout_registry']
        prop = json.loads((Path(root) / PROPOSAL_REL).read_text(encoding='utf-8'))
        ttl = prop['generated_at'] + bounds['max_policy_age_seconds']
''')
rep('''    except (Refuse, OSError, ValueError, KeyError, TypeError) as e:
        out['problems'].append(f'fail_closed:{e}')''', '''    except Exception as e:
        out['problems'].append(f'fail_closed:{type(e).__name__}:{e}')''')
rep('            u = _check_unit(sku, b, units, now)', '            u = _check_unit(sku, b, units, now, market_address)')
rep('''                raise Refuse('above_ceiling')
            out['admitted'][sku] = {'unit': u['unit'], 'grade': u['grade'], 'price': price, 'floor': floor,
                                    'expires_at': u.get('expires_at')}''', '''                raise Refuse('above_ceiling')
            reg = (registry.get(sku) or {}).get('price_credits')
            if reg != price:   # one authoritative price: registry == checkout == native reader, never rewritten
                raise Refuse(f'registry_reader_price_mismatch:{reg}!={price}')
            if not now < ttl:
                raise Refuse('price_ttl_expired')
            out['admitted'][sku] = {'unit': u['unit'], 'grade': u['grade'], 'price': price, 'floor': floor,
                                    'expires_at': u.get('expires_at'), 'cost': u['cost'],
                                    'price_source': 'market_ai_native_reader', 'price_ttl_expires_at': ttl}''')
rep('''            if k == 'sku' and isinstance(v, str):
                acc.add(v)
''', '''            if k == 'sku' and isinstance(v, str):
                acc.add(v)
            elif k == 'unit' and isinstance(v, str):
                acc.add(('unit', v))
''')
i, j = s.index('def post_allowed('), s.index('def sell_phase_app(')
s = s[:i] + '''def post_skus(body, admitted):
    """frozenset of admitted SKUs named by the body, or None (non-JSON, no SKU, acquisition word, non-admitted SKU,
    or a unit id other than the admitted unit of that SKU, e.g. a held unit of the SAME SKU)."""
    try:
        got = _skus(json.loads(body.decode('utf-8')), set())
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    skus = {x for x in got if isinstance(x, str) and x != '!acquisition'}
    units = {x[1] for x in got if isinstance(x, tuple)}
    if not skus or '!acquisition' in got or not skus <= set(admitted):
        return None
    if not units <= {admitted[k]['unit'] for k in skus}:
        return None
    return frozenset(skus)


def post_allowed(body, admitted):
    return post_skus(body, admitted or {}) is not None


class SaleGate:
    """Immutable admitted set (from admit()) + the parent approval expiry. active() turns False at expiry."""

    def __init__(self, admitted, expires_at, clock=time.time):
        self.admitted = copy.deepcopy(admitted) if isinstance(admitted, dict) else {}
        self.expires_at, self.clock = expires_at, clock

    def active(self):
        return bool(self.admitted) and type(self.expires_at) in (int, float) and self.clock() < self.expires_at

    def allows(self, body):
        return self.active() and post_skus(body, self.admitted) is not None

    def card(self, card):
        return filter_card(card, self.admitted)[0] if self.active() else None


def enable_sale_phase(kit, root, gate, tools=(SALE_TOOL,)):
    """Compose onto the VERIFIED hold_maintenance install of this exact kit module (never unwraps it)."""
    rec = hm._INSTALL
    if rec is None or rec.get('kit') is not kit:
        return {'enabled': False, 'reason': 'maintenance_install_not_verified'}
    return hm.enable_sale_phase(root, gate.allows, gate.card, tools, gate.active)


def disable_sale_phase():
    hm.disable_sale_phase()


''' + s[j:]
rep('''    """ASGI wrapper.''', '''    """LEGACY outer ASGI wrapper (kept for the rejection script): it CANNOT undo the installed maintenance 503.
    The production composition is enable_sale_phase().''')
p.write_text(s, encoding='utf-8')
print('patched')
