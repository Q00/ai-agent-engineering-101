from pathlib import Path
S = Path(__file__).resolve().parents[1]


def rep(p, old, new):
    t = p.read_text(encoding='utf-8')
    assert t.count(old) == 1, (p.name, old[:60])
    p.write_text(t.replace(old, new), encoding='utf-8')


mc, blk, tst, act = S / 'make_candidate.py', S / 'rt_scope_block.py', S / 'tmp/new_tests.txt', S / 'actor_fixture_proc.py'
# 3) no owned keyword SKU preselection: context carries catalog count/sha only; model pages via scope_snapshot_read
rep(mc, """    rows, dem = scope_catalog_rows(catalog_raw), scope_demand_obs(demand_raw)
    if len(rows) > SCOPE_MAX_ROWS:                 # real catalog ~5.6k rows: keep only rows a demand text names
        blob = ' '.join(o['text'].lower() for o in dem)
        rows = [r for r in rows if r['sku'].lower() in blob or
                (isinstance(r.get('name'), str) and len(r['name']) >= 3 and r['name'].lower() in blob)][:SCOPE_MAX_ROWS]
    text = json.dumps(dict(facts=compact_facts, catalog=rows, demand=dem), ensure_ascii=False, sort_keys=True,""",
    """    import hashlib
    raw = catalog_raw if isinstance(catalog_raw, bytes) else str(catalog_raw).encode('utf-8')
    cat = dict(rows=len(scope_catalog_rows(catalog_raw)), sha256=hashlib.sha256(raw).hexdigest(),
               read_tool='scope_snapshot_read', page_max=SCOPE_PAGE_MAX)   # complete catalog; the model pages it
    text = json.dumps(dict(facts=compact_facts, catalog=cat, demand=scope_demand_obs(demand_raw)), ensure_ascii=False,
                      sort_keys=True,""")
rep(mc, "SCOPE_MAX_ROWS = 30\n", "SCOPE_PAGE_MAX = 50\n")
# 2) direct DeskToolbox.run wiring + reader tool on .call
rep(mc, """MR_NEW = \"\"\"            if name == 'scope_restock_100a':       # SCOPE CANDIDATE: owned two-stage route only""",
    """MR_NEW = \"\"\"            if name in ('scope_restock_100a', 'scope_snapshot_read'):   # SCOPE CANDIDATE: owned route only""")
rep(mc, "def build():", '''MR_RUN_OLD = """        def listing(self):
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


def build():''')
rep(mc, "'market_runtime.py': sub(src['market_runtime.py'], MR_OLD, MR_NEW, 'mr'),",
    "'market_runtime.py': sub(sub(src['market_runtime.py'], MR_OLD, MR_NEW, 'mr'), MR_RUN_OLD, MR_RUN_NEW, 'mr'),")
rep(blk, """    if tool != SCOPE_TOOL:
        return call_hook(root, args, base_call, log, rpc, refresh, tool=tool)
    a = scope_anchor(root)""", """    if tool == SCOPE_READ_TOOL:
        return scope_snapshot_read(root, args)
    if tool != SCOPE_TOOL:
        return call_hook(root, args, base_call, log, rpc, refresh, tool=tool)
    a = scope_anchor(root)""")
rep(blk, "# ---------------------------------------------------------------- cross-process bridge", '''SCOPE_READ_TOOL = 'scope_snapshot_read'


def scope_run(root, name, mode, args, d, base_run, log):
    """Direct DeskToolbox.run entry: same owned dispatch as .call; executor = the original SDK run, at most once."""
    if not isinstance(args, dict):
        return {'ok': False, 'error': 'scope_precheck:args_malformed'}
    return scope_call(root, name, args, lambda n, a: base_run(n, mode, a, d), log)


def scope_snapshot_read(root, args):
    """Owned READ-ONLY reader: factual rows of the EXACT recorded official snapshots named in the verified bridge
    (immutable DB rows, sha re-checked), bounded offset/limit. No path, glob, other table or financial row."""
    a = scope_anchor(root)
    if a is None:
        return {'ok': False, 'error': 'scope_not_activated'}
    import demand_facts
    root = Path(root).resolve()
    ledger = scope_ledger(root, a)
    b = _bridge(root, ledger)
    snaps = (b or {}).get('snapshots') or {}
    if b is None or b.get('stage') not in ('awaiting_decision', 'decided') or not isinstance(args, dict):
        return {'ok': False, 'error': 'scope_read:no_owned_review'}
    sid, off, lim = args.get('snapshot_id'), args.get('offset', 0), args.get('limit', demand_facts.SCOPE_PAGE_MAX)
    want = {snaps.get('catalog_snapshot_id'): snaps.get('catalog_snapshot_sha256'),
            snaps.get('demand_snapshot_id'): snaps.get('demand_snapshot_sha256')}
    if type(sid) is not int or sid not in want or type(off) is not int or off < 0 or type(lim) is not int \\
            or not 0 < lim <= demand_facts.SCOPE_PAGE_MAX:
        return {'ok': False, 'error': 'scope_read:bad_ref_or_bounds'}
    raw = _snapshot_raw(ledger, sid)
    raw_b = raw if isinstance(raw, bytes) else str(raw).encode('utf-8')
    if hashlib.sha256(raw_b).hexdigest() != want[sid]:
        return {'ok': False, 'error': 'scope_read:sha_mismatch'}
    rows = (demand_facts.scope_catalog_rows(raw) if sid == snaps.get('catalog_snapshot_id')
            else demand_facts.scope_demand_obs(raw, limit=10 ** 6))
    return {'ok': True, 'result': dict(snapshot_id=sid, sha256=want[sid], total=len(rows), offset=off,
                                       rows=rows[off:off + lim])}


# ---------------------------------------------------------------- cross-process bridge''')
rep(blk, "prompt_sha256=_final_sha(nonce, text), context=ctx, stage='awaiting_decision')",
    "prompt_sha256=_final_sha(nonce, text), context=ctx, stage='awaiting_decision', snapshots=owned)")
# 4) explicit miniapp-owner shape only; A2A/customer/handler events rejected even with the copied prompt
rep(blk, """        if not all(getattr(e, 'kind', None) == 'human' and isinstance(getattr(e, 'text', None), str)""",
    """        if not all(getattr(e, 'kind', None) == 'human' and isinstance(getattr(e, 'frm', None), str)
                   and e.frm.startswith('a person in your app (') and getattr(e, 'data', None) in (None, {})
                   and getattr(e, 'task', None) is None and isinstance(getattr(e, 'text', None), str)""")
# tests: model pages the full catalog via the actor reader; direct run denied before grant; a2a copy rejected
rep(tst, """                sku = next(r['sku'] for r in body['catalog'] if r['sku'] not in cr.ELIGIBLE_SKUS)""",
    """                self.assertNotIn('rows_list', body['catalog'])
                sid = json.loads(text.split('Snapshots ', 1)[1])['catalog_snapshot_id']
                page, esc, a2a, run_early = self.actor([
                    dict(op='call', name='scope_snapshot_read', args=dict(snapshot_id=sid, offset=0, limit=50)),
                    dict(op='call', name='scope_snapshot_read', args=dict(snapshot_id=sid + 99, offset=0, limit=50)),
                    dict(op='context', kind='a2a', events=[dict(user='owner', text=text)]),
                    dict(op='run', name=SCOPE, args={'market_decision_id': 1, 'market_decision_sha256': '0' * 64})])
                seen.update(esc=esc, a2a=a2a, run_early=run_early)
                self.assertEqual(page['result']['total'], body['catalog']['rows'])
                sku = next(r['sku'] for r in page['result']['rows'] if r['sku'] not in cr.ELIGIBLE_SKUS)""")
rep(tst, """        self.assertEqual(self.procs, [0, 0])""", """        self.assertEqual(self.procs, [0, 0, 0])
        self.assertIn('bad_ref', seen['esc']['error'])
        self.assertNotIn('OWNED SCOPE', seen['a2a'])
        self.assertIn('no owned decided review', seen['run_early']['error'])          # direct run before grant""")
rep(act, """                evs = [kit.Event('human', f"a person in your app ({e['user']})", str(e['text']).strip()[:2000])""",
    """                evs = [kit.Event(op.get('kind', 'human'), f"a person in your app ({e['user']})",
                                 str(e['text']).strip()[:2000])""")
rep(act, """            else:
                out['results'].append(tb.call(op['name'], op['args']))""", """            elif op['op'] == 'run':                      # direct DeskToolbox.run (not .call)
                out['results'].append(tb.run(op['name'], 'live', op['args'], None))
            else:
                out['results'].append(tb.call(op['name'], op['args']))""")
rep(act, """    with patch.object(base_tb, 'call', lambda s, n, a: executor(n, a)), \\""",
    """    base_run = next(c for c in Tb.__mro__[1:] if 'run' in c.__dict__)
    with patch.object(base_tb, 'call', lambda s, n, a: executor(n, a)), \\
            patch.object(base_run, 'run', lambda s, n, m, a=None, d=None: executor(n, a)), \\""")
