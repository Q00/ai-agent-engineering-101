
B = rg.ELIGIBLE_SKUS_ORDERED[1]


class CorrectionElapsedSpacing(Base):
    """Brief item 1: >= 1800 s ELAPSED between admissions over both routes (a new UTC slot alone is not enough)."""

    def slot_end(self):
        self.clock.t = (int(self.clock.t) // rg.REVIEW_SECONDS + 1) * rg.REVIEW_SECONDS - 1
        return self.clock.t

    def test_old_then_new_across_slot_boundary_2s_refused_exact_1800_ok(self):
        first = self.slot_end()
        self.buy_old(A, 1, 100)
        self.clock.t = first + 2
        self.refused(lambda: self.buy_new(X, 1, 100), 'review spacing')
        self.clock.t = first + rg.REVIEW_SECONDS - 1
        self.refused(lambda: self.buy_new(X, 1, 100), 'review spacing')
        self.clock.t = first + rg.REVIEW_SECONDS                     # exact 1800 s: admitted
        self.buy_new(X, 1, 100)
        self.assertEqual([i['route'] for i in self.g()['intents']], ['original', 'amendment'])

    def test_new_then_old_across_slot_boundary_2s_refused_exact_1800_ok(self):
        first = self.slot_end()
        self.buy_new(X, 1, 100)
        self.clock.t = first + 2      # the unmodified original guard passes its slot check; the SQLite trigger refuses
        self.refused(lambda: self.buy_old(A, 1, 100), 'nothing signed')
        self.clock.t = first + rg.REVIEW_SECONDS - 1
        self.refused(lambda: self.buy_old(A, 1, 100), 'nothing signed')
        self.assertEqual(len(self.g()['intents']), 1)
        self.clock.t = first + rg.REVIEW_SECONDS
        self.buy_old(A, 1, 100)
        self.assertEqual([i['route'] for i in self.g()['intents']], ['amendment', 'original'])

    def test_two_old_originals_obey_elapsed_bound_after_migration(self):
        first = self.slot_end()
        self.buy_old(A, 1, 100)
        self.clock.t = first + 2
        self.refused(lambda: self.buy_old(B, 1, 100), 'nothing signed')
        self.assertEqual(len(self.g()['intents']), 1)
        self.clock.t = first + rg.REVIEW_SECONDS
        self.buy_old(B, 1, 100)
        self.assertEqual(len(self.g()['intents']), 2)

    def test_clock_regression_refused_both_routes(self):
        self.buy_new(X, 1, 100)
        self.clock.t -= 5
        self.refused(lambda: self.buy_new(Y, 1, 100), 'clock regression')
        self.refused(lambda: self.buy_old(A, 1, 100), 'nothing signed')
        self.assertEqual(len(self.g()['intents']), 1)

    def raw_insert(self, table, created):
        con = self.amend.connect()
        con.row_factory = sqlite3.Row
        try:
            r = dict(con.execute(f'select * from {table} order by id desc limit 1').fetchone())
            r.update(id=r['id'] + 100, cycle_id=r['cycle_id'] + 'z', quote_id=r['quote_id'] + 'z',
                     review_slot=r['review_slot'] + 100, preintent_sha256='f' * 64, nonce=str(int(r['nonce']) + 100),
                     signed_hash=None, status='presign', signed_at=None, created=created, total_wei='1')
            if 'market_decision_id' in r:
                r['market_decision_id'] += 100
            con.execute('begin immediate')
            try:
                con.execute(f"insert into {table} ({','.join(r)}) values ({','.join('?' * len(r))})", list(r.values()))
            finally:
                con.execute('rollback')
        finally:
            con.close()

    def test_sql_trigger_spacing_without_python_both_tables(self):
        self.buy_old(A, 1, 100)
        for table in ('intents', 'amend_intents'):
            if table == 'amend_intents':                  # needs a template row: admit one properly first
                self.next_review()
                self.buy_new(X, 1, 100)
            last = self.g()['last_created']
            for created in (last + 1, last + rg.REVIEW_SECONDS - 1, last - 1):
                with self.assertRaises(sqlite3.IntegrityError) as e:
                    self.raw_insert(table, created)
                self.assertIn('review spacing', str(e.exception))
            self.raw_insert(table, last + rg.REVIEW_SECONDS)          # exact 1800: trigger admits (rolled back)


class CorrectionMarketDecisionBinding(Base):
    """Brief item 3: a valid catalog SKU + any current observation is NOT a grant; only the bound decision."""

    def test_missing_decision_refused_parent_probe_case(self):
        cat, dem = self.snaps()
        self.refused(lambda: self.buy_new(Y, 1, 100, snap=(cat, dem)), 'market decision binding missing')
        self.assertEqual(self.g()['intents'], [])

    def test_valid_catalog_sku_not_selected_by_decision_refused(self):
        cat, dem = self.snaps()
        dec = self.decide(X, cat, dem)
        self.refused(lambda: self.buy_new(Y, 1, 100, snap=(cat, dem), decision=dec), "['sku']")
        (self.root / sa.PREINTENT_DIR / f'amend_intent_{Y}.c1.json').unlink()
        self.buy_new(X, 1, 100, snap=(cat, dem), decision=dec)             # the selected SKU: seam positive
        self.assertEqual([i['sku'] for i in self.g()['intents']], [X])

    def test_changed_conditions_obs_price_snapshot_refused(self):
        cat, dem = self.snaps(dem=demand(self.clock(), refs=('handler_in:aaaa', 'handler_in:bbbb')))
        dec = self.decide(X, cat, dem)
        f = self.root / sa.PREINTENT_DIR / f'amend_intent_{X}.c1.json'
        self.refused(lambda: self.buy_new(X, 1, 100, snap=(cat, dem), decision=dec,
                                          conditions={'grade': 'A', 'max_credits': None, 'min_life_s': None}),
                     "['conditions']")
        f.unlink()
        self.refused(lambda: self.buy_new(X, 1, 100, snap=(cat, dem), decision=dec, obs=('handler_in:bbbb',)),
                     "['obs']")
        f.unlink()
        repriced = [dict(CATALOG[0], list_price=2000), CATALOG[1]]
        cat2 = self.amend.record_snapshot('catalog', fetch=lambda: repriced)
        self.refused(lambda: self.buy_new(X, 1, 100, snap=(cat2, dem), decision=dec), 'catalog_snapshot')
        f.unlink()
        self.assertEqual(self.g()['intents'], [])

    def test_decision_reuse_tamper_and_unknown_refused(self):
        cat, dem = self.snaps()
        dec = self.decide(X, cat, dem)
        self.buy_new(X, 1, 100, snap=(cat, dem), decision=dec)
        self.next_review()
        cat2, dem2 = self.snaps()
        f = self.root / sa.PREINTENT_DIR / f'amend_intent_{X}.c2.json'
        self.refused(lambda: self.buy_new(X, 2, 100, snap=(cat, dem), decision=dec), 'already used')
        f.unlink()
        self.refused(lambda: self.buy_new(Y, 1, 100, snap=(cat2, dem2), decision=dict(dec, id=999)), 'not recorded')
        (self.root / sa.PREINTENT_DIR / f'amend_intent_{Y}.c1.json').unlink()
        self.refused(lambda: self.buy_new(Y, 1, 100, snap=(cat2, dem2), decision=dict(dec, sha256='0' * 64)),
                     'tampered')
        con = self.amend.connect()
        try:
            self.refused(lambda: con.execute("update market_decisions set sku = 'Gz0000003'"), 'immutable')
            self.refused(lambda: con.execute('delete from market_decisions'), 'immutable')
        finally:
            con.close()
        self.assertEqual(len(self.g()['intents']), 1)

    def test_fake_or_caller_official_decision_provenance_refused(self):
        cat, dem = self.snaps()
        d = dict(schema=sa.DECISION_SCHEMA, amendment_id=sa.AMENDMENT_ID, review_event='caller:1',
                 catalog_snapshot_id=cat['id'], catalog_snapshot_sha256=cat['sha256'], demand_snapshot_id=dem['id'],
                 demand_snapshot_sha256=dem['sha256'], obs=['handler_in:aaaa'], sku=X,
                 conditions={'grade': None, 'max_credits': None, 'min_life_s': None}, resale_credits=3000)
        for inv in (None, {'official': True}, True, 'official'):    # caller flags never authorize
            self.refused(lambda: self.amend.record_official_decision(d, inv), 'not integrated')
        con = self.amend.connect()
        try:                                                   # a direct DB writer cannot plant 'official' either
            self.refused(lambda: con.execute(
                'insert into market_decisions(provenance, decision, sha256, sku, decided_at, recorded) '
                'values (?, ?, ?, ?, ?, ?)', (sa.OFFICIAL_DECISION, sa.canon(d), 'x', X, 0, 0)), 'PENDING')
            self.assertEqual(con.execute('select count(*) from market_decisions').fetchone()[0], 0)
        finally:
            con.close()
        dec = self.amend.record_fixture_decision(d)
        self.assertEqual(dec['provenance'], sa.FIXTURE)
        prod = sa.AmendmentLedger(self.root, self.init_id, clock=self.clock)      # production provenance set
        self.refused(lambda: prod.read_decision(dec['id'], dec['sha256']), 'not an official market-AI decision')
        self.assertNotIn(sa.FIXTURE, sa.PRODUCTION_PROVENANCE)
        self.refused(lambda: self.amend.record_fixture_decision(dict(d, obs=['handler_in:nope'])),
                     'not in the owned demand snapshot')
        self.refused(lambda: self.amend.record_fixture_decision(dict(d, sku='Gnotincat')), 'exactly one SKU')
        self.refused(lambda: self.amend.record_fixture_decision(dict(d, sku=A)), 'sku_not_amendment_route')
        self.refused(lambda: self.amend.record_fixture_decision(dict(d, resale_credits=0)), 'resale_required')
        self.refused(lambda: self.amend.record_fixture_decision(dict(d, keyword='x')), 'schema')


class CorrectionPrecheck(Base):
    """scope_routing.precheck reads the decision from the ledger; caller demand_match is compared, never trusted."""

    def setUp(self):
        super().setUp()
        import scope_routing as sr
        self.sr = sr
        p = patch.object(sr, 'DEPENDENCIES', {})              # fixture root has no production files
        p.start()
        self.addCleanup(p.stop)

    def pre(self, args):
        return self.sr.precheck(self.root, self.amend, args, self.clock())

    def test_precheck_binding_spacing_and_regression(self):
        cat, dem = self.snaps()
        dec = self.decide(X, cat, dem)
        args = dict(market_decision_id=dec['id'], market_decision_sha256=dec['sha256'])
        caller_dm = dict(obs=['handler_in:aaaa'], sku=Y, grade=None, max_credits=None, min_life_s=None,
                         resale_credits=3000)
        self.refused(lambda: self.pre(args), 'HOLD:generic_checkout_unregistered')   # decision verified, then HOLD
        self.refused(lambda: self.pre({}), 'market decision binding missing')
        self.refused(lambda: self.pre({'demand_match': caller_dm}), 'market decision binding missing')
        self.refused(lambda: self.pre(dict(args, demand_match=caller_dm)), 'demand_match_not_the_market_decision')
        self.buy_old(A, 1, 100)
        t = self.clock.t
        self.clock.t = t + 2
        self.refused(lambda: self.pre(args), 'review_spacing_under_1800s')
        self.clock.t = t - 5
        self.refused(lambda: self.pre(args), 'clock_regression')

