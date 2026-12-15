p='owner_batch.py'; s=open(p,encoding='utf8').read()
i=s.index('def _admit('); j=s.index('def native_price_readiness(')
new='''def _admit(con, lease_id, decision_id, idx, sku, q, max_gas_wei, now):
    """ONE immediate transaction: batch_units row + (native quotes) the frozen pay binding. Native quotes carry a
    placeholder identity; the actual (address, chain, nonce) is persisted by BatchLedger.sign before signing."""
    if not (_int(max_gas_wei, 0) and _int(q.get('total'), 1)):
        raise Halt('admission_inputs_malformed')
    total = q['total'] * CREDIT_WEI + max_gas_wei
    con.execute('begin immediate')
    try:
        cur = con.execute('insert into batch_units(lease_id, decision_id, unit_index, sku, quote_id, credits, address, '
                          'chain_id, nonce, max_gas_wei, total_wei, status, created) values (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                          (lease_id, decision_id, idx, sku, q['qid'], str(q['total']), q['address'], q['chain_id'],
                           str(q['nonce']), str(max_gas_wei), str(total), 'presign', now))
        if 'pay' in q:
            nt.bind_pay(con, cur.lastrowid, q, now)
        con.execute('commit')
        return cur.lastrowid
    except BaseException:
        con.execute('rollback')
        raise


def _gas_inputs_problem(gas_reserve_credits, max_gas_wei):
    if not (_int(gas_reserve_credits, 0) and _int(max_gas_wei, 0)):
        return 'gas_inputs_not_nonnegative_int'
    if gas_reserve_credits < -(-max_gas_wei // CREDIT_WEI):
        return 'gas_reserve_credits_below_ceil_max_gas_wei'
    return None


def run_batch(con, kit, decision_id, *, gas_reserve_credits, max_gas_wei, fresh_budget, readiness,
              clock=time.time):
    """Sequential units. Each unit: fresh budget -> checkout readiness (BEFORE pay) -> ONE authentic quote ->
    reject-only gate -> atomic admission (+pay binding) -> pay the SAME quote's pay object -> verify the signer-persisted
    signed row == returned tx -> confirm SAME quote -> actual unit facts == quote -> readiness again.
    Native kits (kit.native is True) require a snapshot-bound decision. Non-native kits only with kit.fixture is True.
    Any uncertainty halts the whole batch. Returns per-unit receipts; raises Halt with exact reason."""
    native = getattr(kit, 'native', False) is True
    if not native and getattr(kit, 'fixture', False) is not True:
        raise Halt('kit_not_native_and_not_explicit_fixture')
    g = _gas_inputs_problem(gas_reserve_credits, max_gas_wei)
    if g:
        raise Halt(g)
    row = con.execute('select lease_id, decision, provenance from batch_decisions where id = ?',
                      (decision_id,)).fetchone()
    if row is None:
        raise Halt('decision_missing')
    lease_id, d = row[0], json.loads(row[1])
    if native and row[2] != DECISION_PROVENANCE:
        raise Halt('native_requires_snapshot_bound_decision')
    c = d['customer_conditions']
    dm = dict(sku=d['sku'], grade=c['grade'], max_credits=c['max_credits'], min_life_s=c['min_life_s'],
              resale_credits=d['resale_credits'])
    done = con.execute('select count(*) from batch_units where decision_id = ?', (decision_id,)).fetchone()[0]
    receipts = []
    for idx in range(done + 1, d['proposed_purchase_qty'] + 1):
        st = ledger_status(con)
        if st['unresolved']:
            raise Halt(f'UNKNOWN/unresolved intents: {st["unresolved"]}')
        fb = fresh_budget()
        if not (isinstance(fb, dict) and _int(fb.get('remaining_wei'), 0) and fb.get('fresh') is True):
            raise Halt('fresh_budget_unknown')
        remaining = min(fb['remaining_wei'], st['remaining_wei'])
        pre = readiness(d['sku'], None)
        if pre is not True:
            raise Halt(f'checkout_readiness_missing_prepay:{pre}')
        try:
            q = kit.quote(d['sku'])
        except Exception as e:
            raise Halt(f'quote_refused:{e}')
        gate = qg.quote_gate(dm, q.get('unit'), q.get('total'), q.get('qid'), q.get('deadline'), gas_reserve_credits,
                             now=clock())
        if gate:
            raise Halt(f'quote_gate:{gate}')
        if q['total'] * CREDIT_WEI + max_gas_wei > remaining:
            raise Halt('insufficient_remaining_budget')
        try:
            uid = _admit(con, lease_id, decision_id, idx, d['sku'], q, max_gas_wei, clock())
        except sqlite3.IntegrityError as e:
            raise Halt(f'admission_refused:{e}')
        try:
            tx = kit.pay(q) if native else kit.pay(q['qid'])
        except Exception as e:
            raise Halt(f'pay_outcome_UNKNOWN:{type(e).__name__}')    # unit stays presign => blocks everything
        if native:
            r0 = con.execute('select status, signed_hash from batch_units where id = ?', (uid,)).fetchone()
            if not (isinstance(tx, str) and r0 == ('signed', tx.lower())):
                raise Halt('pay_tx_not_the_signer_persisted_hash_UNKNOWN')
        else:                                          # explicit fixture path only (no signer in the loop)
            con.execute("update batch_units set status = 'signed', signed_hash = ?, signed_at = ? where id = ?",
                        (tx, clock(), uid))
        try:
            facts = kit.confirm(q, tx) if native else kit.confirm(q['qid'])
        except Exception as e:
            con.execute("insert into batch_outcomes values (?, 'unknown', ?, ?, ?)",
                        (uid, tx, canon({'error': type(e).__name__}), clock()))
            raise Halt(f'confirm_UNKNOWN:{type(e).__name__}')
        u = q['unit']
        actual_ok = (isinstance(facts, dict) and facts.get('qid') == q['qid'] and facts.get('unit') == u['unit']
                     and facts.get('sku') == d['sku'] and facts.get('grade') == u.get('grade')
                     and facts.get('expires_at') == u.get('expires_at') and facts.get('cost') == q['total'])
        con.execute('insert into batch_outcomes values (?, ?, ?, ?, ?)',
                    (uid, 'confirmed' if actual_ok else 'unknown', tx, canon(facts if isinstance(facts, dict)
                                                                             else {'raw': repr(facts)}), clock()))
        if not actual_ok:
            raise Halt('confirmed_facts_mismatch_UNKNOWN')
        r = readiness(d['sku'], facts)
        receipts.append(dict(unit_index=idx, qid=q['qid'], unit=u['unit'], tx=tx, cost=q['total'], ready=r))
        if r is not True:
            raise Halt(f'price_checkout_readiness_missing:{r}')
    return receipts


'''
s=s[:i]+new+s[j:]
s+='''

CHECKOUT_ACTIVATION_REL = 'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'   # generic_sku_checkout@6 loader
CHECKOUT_LOGIC_REL = 'tools/generic_sku_checkout/logic.py'
REGISTRY_KEYS = {'tool', 'logic_sha256', 'price_credits', 'journal_id', 'kind'}


def checkout_readiness(root=ROOT):
    """Exact loader paths of tools/.deprecated/generic_sku_checkout@6/logic.py (read-only, no JWT): accepted
    activation, registry entry bound to the CURRENT generic_sku_checkout logic hash, journal file present."""
    root = Path(root)

    def ready(sku, facts=None):
        try:
            a = json.loads((root / CHECKOUT_ACTIVATION_REL).read_text(encoding='utf8'))
            own = hashlib.sha256((root / CHECKOUT_LOGIC_REL).read_bytes()).hexdigest()
        except (OSError, ValueError) as e:
            return f'checkout_activation_unreadable:{type(e).__name__}'
        if not isinstance(a, dict) or a.get('accepted') is not True or not isinstance(a.get('checkout_registry'), dict):
            return 'checkout_activation_not_accepted'
        r = a['checkout_registry'].get(sku)
        if not isinstance(r, dict) or set(r) != REGISTRY_KEYS or r['tool'] != 'generic_sku_checkout' \\
                or r['logic_sha256'] != own or not _int(r['price_credits'], 1) or r['kind'] not in ('goods', 'food'):
            return f'no_checkout_registry_for_{sku}'
        if not (root / 'demand_checkout_records' / f'{sku}.json').is_file():
            return f'no_checkout_journal_for_{sku}'
        return True
    return ready


def combined_readiness(root=ROOT):
    price, chk = native_price_readiness(root), checkout_readiness(root)

    def ready(sku, facts=None):
        p = price(sku, facts)
        return chk(sku, facts) if p is True else p
    return ready


def checkout_producer_proposal(con, decision_id, root=ROOT):
    """Producer for the AI-selected SKU/resale price: the exact registry entry the @6 loader requires. Price is the
    recorded Market-AI resale_credits (no engineering price policy). NOT applied: the parent must merge it into
    CHECKOUT_ACTIVATION_REL and create the journal via the existing checkout flow."""
    d = json.loads(con.execute('select decision from batch_decisions where id = ?', (decision_id,)).fetchone()[0])
    own = hashlib.sha256((Path(root) / CHECKOUT_LOGIC_REL).read_bytes()).hexdigest()
    jid = 'ob-' + hashlib.sha256(f'{BATCH_ID}|{decision_id}|{d["sku"]}'.encode()).hexdigest()[:32]
    return {'sku': d['sku'], 'entry': dict(tool='generic_sku_checkout', logic_sha256=own,
                                          price_credits=d['resale_credits'], journal_id=jid, kind='goods'),
            'journal_path': f'demand_checkout_records/{d["sku"]}.json', 'applied': False,
            'missing': 'parent must merge entry into ' + CHECKOUT_ACTIVATION_REL + ' (accepted:true) and create the '
                       'journal with the existing checkout flow; kind=goods is an assumption to confirm'}
'''
open(p,'w',encoding='utf8').write(s)