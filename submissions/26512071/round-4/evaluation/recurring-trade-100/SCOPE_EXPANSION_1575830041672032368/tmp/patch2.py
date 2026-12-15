from pathlib import Path
p = Path(__file__).resolve().parents[1] / 'scope_amendment_guard.py'
s = p.read_text(encoding='utf-8')
Q = '"""'


def rep(a, b):
    global s
    assert s.count(a) == 1, (a, s.count(a))
    s = s.replace(a, b)


rep("""        if row[1] not in self.accepted:
            raise GuardRejected(f'{kind} snapshot provenance {row[1]!r} is not official evidence')""",
    """        if row[1] not in self.accepted or row[1] not in (KIND_PROVENANCE[kind], FIXTURE):
            raise GuardRejected(f'{kind} snapshot provenance {row[1]!r} is not official evidence')""")

rep("    def global_snapshot(self):", f"""    # ---------------------------------------------------------------- market-AI decision binding
    def record_official_decision(self, decision, invocation=None):
        {Q}INERT trusted-consumer seam. The official market-AI decision must come from the owned runtime's
        server-owned invocation context (not a caller value). That producer is not integrated in this stage, so this
        ALWAYS fails closed and writes nothing, whatever `invocation` claims (e.g. {{'official': True}}).{Q}
        raise GuardUnavailable('official market-AI decision writer not integrated (PENDING owned runtime '
                               'integration); nothing recorded')

    def record_fixture_decision(self, decision):
        {Q}Test-only writer: provenance 'fixture' (refused by production ledgers). Content is validated against the
        referenced snapshots exactly as at admission.{Q}
        return self._record_decision(decision, FIXTURE)

    def _record_decision(self, decision, prov):
        why = _decision_problem(decision)
        if why:
            raise GuardRejected('market decision ' + why)
        raw = canon(decision)
        now = self.clock()
        con = self.connect()
        try:
            con.execute('begin immediate')
            try:
                self._decision_facts(con, decision, now, prov)
                did = con.execute('insert into market_decisions(provenance, decision, sha256, sku, decided_at, '
                                  'recorded) values (?, ?, ?, ?, ?, ?)',
                                  (prov, raw, _sha(raw), decision['sku'], now, time.time())).lastrowid
                con.execute('commit')
            except BaseException:
                if con.in_transaction:
                    con.execute('rollback')
                raise
        finally:
            con.close()
        return dict(id=did, sha256=_sha(raw), provenance=prov)

    def _decision_facts(self, con, d, now, writer_prov=None):
        {Q}Decision content vs the immutable snapshots it names (sku exactly once in catalog, obs present+current).
        A writer of provenance P may only cite snapshots of the same trust level (fixture decision -> fixture snaps).{Q}
        saved = self.accepted
        if writer_prov is not None:
            self.accepted = frozenset({{FIXTURE}}) if writer_prov == FIXTURE else frozenset(PRODUCTION_PROVENANCE)
        try:
            catalog = self._read_snapshot(con, d['catalog_snapshot_id'], d['catalog_snapshot_sha256'], 'catalog', now)
            demand = self._read_snapshot(con, d['demand_snapshot_id'], d['demand_snapshot_sha256'], 'demand', now)
        finally:
            self.accepted = saved
        if not isinstance(catalog, list) or sum(1 for x in catalog if isinstance(x, dict)
                                                and x.get('sku') == d['sku']) != 1:
            raise GuardRejected(f"{{d['sku']!r}} is not exactly one SKU of the official catalog snapshot")
        obs = {{o.get('ref'): o for o in (demand.get('observations') if isinstance(demand, dict) else None) or []
               if isinstance(o, dict)}}
        for ref in d['obs']:
            o = obs.get(ref)
            if o is None:
                raise GuardRejected(f'demand observation {{ref!r}} not in the owned demand snapshot')
            at = o.get('at')
            if type(at) not in (int, float) or not 0 <= now - at <= DEMAND_MAX_AGE:
                raise GuardRejected(f'demand observation {{ref!r}} is not current')
        return catalog, demand

    def _read_decision(self, con, did, sha, now):
        if type(did) is not int or not isinstance(sha, str):
            raise GuardRejected('market decision binding missing; no market-AI decision selected this purchase')
        row = con.execute('select provenance, decision, sha256, decided_at from market_decisions where id = ?',
                          (did,)).fetchone()
        if row is None:
            raise GuardRejected(f'market decision {{did}} not recorded by the trusted writer')
        if row[2] != sha or _sha(row[1]) != sha:
            raise GuardRejected(f'market decision {{did}} tampered / sha mismatch')
        if row[0] not in self.accepted or row[0] not in (OFFICIAL_DECISION, FIXTURE):
            raise GuardRejected(f'market decision provenance {{row[0]!r}} is not an official market-AI decision')
        if not 0 <= now - row[3] <= SNAPSHOT_MAX_AGE:
            raise GuardRejected('market decision is stale or from the future')
        d = json.loads(row[1].decode('utf-8'))
        why = _decision_problem(d)
        if why:
            raise GuardRejected('market decision ' + why)
        return d

    def read_decision(self, did, sha, now=None):
        {Q}Read-only (precheck): the bound decision plus its catalog/demand snapshots, all re-verified.{Q}
        now = self.clock() if now is None else now
        con = self.connect()
        try:
            d = self._read_decision(con, did, sha, now)
            catalog, demand = self._decision_facts(con, d, now)
            used = con.execute('select 1 from amend_intents where market_decision_id = ?', (did,)).fetchone()
        finally:
            con.close()
        if used:
            raise GuardRejected('market decision already used by an admission')
        return d, catalog, demand

    def global_snapshot(self):""")

rep("""'select i.id, i.cycle_id, i.sku, i.total_wei, i.status, o.status, i.review_slot from intents i '""",
    """'select i.id, i.cycle_id, i.sku, i.total_wei, i.status, o.status, i.review_slot, i.created from intents i '""")
rep("""'select a.id, a.cycle_id, a.sku, a.total_wei, a.status, o.status, a.review_slot from amend_intents a '""",
    """'select a.id, a.cycle_id, a.sku, a.total_wei, a.status, o.status, a.review_slot, a.created '
                       'from amend_intents a '""")
rep("""                                  outcome=r[6] or 'UNKNOWN', review_slot=r[7]) for r in rows],""",
    """                                  outcome=r[6] or 'UNKNOWN', review_slot=r[7], created=r[8]) for r in rows],
                    last_created=max((r[8] for r in rows), default=None),""")

rep("""            old = con.execute('select i.id, i.review_slot, i.quote_id, i.total_wei, o.status from intents i '""",
    """            old = con.execute('select i.id, i.review_slot, i.quote_id, i.total_wei, o.status, i.created '
                              'from intents i '""")
rep("""                               'a.preintent_sha256, a.review_slot, o.status from amend_intents a '""",
    """                               'a.preintent_sha256, a.review_slot, o.status, a.created, a.market_decision_id '
                               'from amend_intents a '""")
rep("""                    raise GuardRejected(f'demand observation {ref!r} is not current')
            same =""", """                    raise GuardRejected(f'demand observation {ref!r} is not current')
            dm = self._read_decision(con, p.market_decision_id, p.market_decision_sha256, now)
            bound = dict(sku=p.sku, catalog_snapshot_id=p.catalog_snapshot_id,
                         catalog_snapshot_sha256=p.catalog_snapshot_sha256, demand_snapshot_id=p.demand_snapshot_id,
                         demand_snapshot_sha256=p.demand_snapshot_sha256, obs=list(p.demand_obs),
                         conditions=p.conditions)
            diff = sorted(k for k, v in bound.items() if dm[k] != v)
            if diff:
                raise GuardRejected(f'preintent does not match the market-AI decision {p.market_decision_id} {diff}')
            if any(r[10] == p.market_decision_id for r in rows):
                raise GuardRejected('market decision already used by an admission')
            same =""")
rep("""            slot = int(now // rg.REVIEW_SECONDS)
            if any(r[1] == slot for r in old) or any(r[7] == slot for r in rows):""",
    """            slot = int(now // rg.REVIEW_SECONDS)
            last = max([r[5] for r in old] + [r[9] for r in rows], default=None)
            if last is not None and now < last:
                raise GuardRejected('clock regression: now is before the last admission (either route); hold')
            if last is not None and now - last < rg.REVIEW_SECONDS:
                raise GuardRejected(f'review spacing {now - last:.0f} s < {rg.REVIEW_SECONDS} s since the last '
                                    'admission (either route)')
            if any(r[1] == slot for r in old) or any(r[7] == slot for r in rows):""")
rep("""                               json.dumps(list(p.demand_obs)), str(p.credits),""",
    """                               json.dumps(list(p.demand_obs)), p.market_decision_id, str(p.credits),""")

rep("""    conditions: dict
    sha256: str""", """    conditions: dict
    market_decision_id: object
    market_decision_sha256: object
    sha256: str""")
rep("def _parse(path, raw):", f"""def _decision_problem(d):
    {Q}Shape of a market-AI decision record (content only; provenance/binding are checked by the ledger).{Q}
    if not isinstance(d, dict) or frozenset(d) != DECISION_KEYS or d['schema'] != DECISION_SCHEMA \\
            or d['amendment_id'] != AMENDMENT_ID:
        return 'schema'
    if not (isinstance(d['review_event'], str) and OBS_RE.fullmatch(d['review_event'])):
        return 'review_event_malformed'
    if any(type(d[k]) is not int or d[k] < 1 for k in ('catalog_snapshot_id', 'demand_snapshot_id')) \\
            or not all(isinstance(d[k], str) and rg.SHA.fullmatch(d[k])
                       for k in ('catalog_snapshot_sha256', 'demand_snapshot_sha256')):
        return 'snapshot_binding_malformed'
    o = d['obs']
    if not isinstance(o, list) or not o or len(o) > 8 or len(set(o)) != len(o) \\
            or not all(isinstance(x, str) and OBS_RE.fullmatch(x) for x in o):
        return 'obs_malformed'
    if not isinstance(d['sku'], str) or not rg.SKU_RE.fullmatch(d['sku']) or d['sku'] in rg.ELIGIBLE_SKUS:
        return 'sku_not_amendment_route'
    if type(d['resale_credits']) is not int or d['resale_credits'] <= 0:
        return 'resale_required'
    return conditions_problem(d['conditions'])


def _parse(path, raw):""")
rep("""    why = conditions_problem(x['conditions'])
    if why:
        raise GuardRejected(why)
""", """    why = conditions_problem(x['conditions'])
    if why:
        raise GuardRejected(why)
    mid, msha = x['market_decision_id'], x['market_decision_sha256']   # null => refused at admission (no decision)
    if (mid is None) != (msha is None) or (mid is not None and (type(mid) is not int or mid < 1 or
                                                                 not isinstance(msha, str) or not rg.SHA.fullmatch(msha))):
        raise GuardRejected('market decision binding malformed')
""")
rep("""                       x['demand_snapshot_sha256'], tuple(obs), dict(x['conditions']), _sha(raw))""",
    """                       x['demand_snapshot_sha256'], tuple(obs), dict(x['conditions']), mid, msha, _sha(raw))""")
p.write_text(s, encoding='utf-8')
print('ok')
