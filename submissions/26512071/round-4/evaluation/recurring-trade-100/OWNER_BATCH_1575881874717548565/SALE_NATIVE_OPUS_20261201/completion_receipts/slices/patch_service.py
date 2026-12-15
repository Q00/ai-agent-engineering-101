"""Splices COMPLETION_20261201 slice code into the EXISTING sale_service.py (minimal, marker-bounded replacements)."""
from pathlib import Path
P = Path(__file__).resolve().parents[2] / 'sale_service.py'
s = P.read_text(encoding='utf-8')


def between(start, end, new, keep_end=True):
    global s
    i = s.index(start); j = s.index(end, i)
    assert s.count(start) == 1, start
    s = s[:i] + new + (s[j:] if keep_end else s[j + len(end):])


def rep(a, b):
    global s
    assert s.count(a) == 1, a
    s = s.replace(a, b)


between('Cost: SDK fee contract', '"""\nimport hashlib', '''Cost (COMPLETION_20261201, corrected contract): the parent-fixed inventory bridge exposes per-unit cost/kind and
storage_due_with_next_lot / storage_per_day / storage_charged_every_seconds. cost_check uses the FRESH whole-shop due as a
conservative UNIT UPPER BOUND (not a verified allocation) + future storage over the handoff buffer and one charge interval on
the whole goods base + acquisition paid+gas + maroo SDK shop fee -> must leave a positive net. Missing fields refuse (never 0).
Checked before sign AND immediately before JWT handoff; drift withholds the JWT but keeps the signed obligation. No
indefinite-future settlement guarantee; rollback/TTL cannot revoke an issued JWT. metadata.from is UNVERIFIED.
Authority: activation must carry a parent-only HMAC bound to exact root/wallet/shop_url/market/source closure/generation.
Price: provide_price runs the ORIGINAL native price_reader on the root; activation binds proposal sha + TTL (no renewal).
Claims: CLAIM_<unit>.json via O_CREAT|O_EXCL in the shared --state-dir + fsynced SIGN_JOURNAL.jsonl; never auto-stolen.''')
rep('import hashlib\n', 'import hashlib\nimport hmac\nimport math\nimport urllib.parse\n')

between('KNOWN_COST = 8757.175', 'class _NativeProxy:', '''KNOWN_COST = 8757.175            # paid 7906 (7742 goods + 164 then-existing storage) + gas 851.175 (COST_PROOF)
UNIT_GOODS_COST = 7742           # corrected inventory contract: per-unit goods cost of u-dd53f4c44960
MAX_TTL = 900
HANDOFF_BUFFER_S = MAX_TTL       # conservative response/sign/handoff elapsed-time buffer
STATE_DIR = HERE / 'service_state'
OFFICIAL_MARKET_HOST = 'market.ourolabs.ai'
SOURCE_CLOSURE = ('sale_service.py', 'sale_native.py')
COST_DISCLOSURE = ('whole-shop storage_due_with_next_lot is a conservative UPPER BOUND for this unit, not a verified allocation; '
                   'future storage bounded over handoff buffer + one charge interval only; no indefinite-future settlement '
                   'guarantee; issued JWT not revocable; buyer metadata.from UNVERIFIED')


def _jl(p):
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def _wj(p, obj):
    tmp = Path(str(p) + '.tmp%d' % os.getpid())
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, p)


def _num(x):
    return type(x) in (int, float) and x == x


def source_closure_sha():
    h = hashlib.sha256()
    for f in [HERE / n for n in SOURCE_CLOSURE] + [Path(sn.SDK) / n for n in sn.SDK_FILES]:
        h.update(f.name.encode() + b'\\0' + hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def binding(root, wallet, shop_url, market, generation):
    return {'root': str(Path(root).resolve()), 'wallet': str(wallet).lower(), 'shop_url': shop_url,
            'market': str(market).rstrip('/'), 'source_closure': source_closure_sha(), 'generation': generation}


def _canon(a):
    return json.dumps({k: v for k, v in a.items() if k != 'authority'}, sort_keys=True, separators=(',', ':')).encode()


def sign_authority(a, key):
    """Parent-only. key = private parent HMAC key bytes (never written by this module)."""
    return dict(a, authority={'alg': 'HMAC-SHA256', 'mac': hmac.new(key, _canon(a), hashlib.sha256).hexdigest()})


def verify_authority(a, key, expect):
    if not key:
        return ['authority_key_absent']
    au = a.get('authority')
    if not (isinstance(au, dict) and au.get('alg') == 'HMAC-SHA256' and isinstance(au.get('mac'), str)):
        return ['authority_absent']
    if not hmac.compare_digest(au['mac'], hmac.new(key, _canon(a), hashlib.sha256).hexdigest()):
        return ['authority_mac']
    if type((a.get('bind') or {}).get('generation')) is not int or a['bind'] != expect:
        return ['authority_bind']
    return []


def environment_problems(mode, root, market):
    real = Path(root).resolve() == Path(sn.ROOT).resolve()
    u = urllib.parse.urlparse(str(market))
    official = u.hostname == OFFICIAL_MARKET_HOST
    if mode == 'fixture':
        return ['fixture_on_real_root'] * real + ['fixture_on_official_market'] * official
    return ['production_requires_real_root'] * (not real) + ['production_requires_official_market'] * (not (official and u.scheme == 'https'))


def cost_check(inv, price, unit):
    """Corrected-contract conservative handoff net. Returns facts or raises Refuse. Missing field never means 0."""
    inv = inv if isinstance(inv, dict) else {}
    due, spd, every = inv.get('storage_due_with_next_lot'), inv.get('storage_per_day'), inv.get('storage_charged_every_seconds')
    if not _num(due) or due < 0:
        raise sn.Refuse('cost_fresh_due_absent')
    if not _num(spd) or spd <= 0:
        raise sn.Refuse('cost_storage_rate_absent')
    if not _num(every) or every <= 0:
        raise sn.Refuse('cost_storage_interval_absent')
    units = [u for u in inv.get('units') or [] if isinstance(u, dict)]
    mine = [u for u in units if u.get('unit') == unit]
    if len(mine) != 1 or mine[0].get('kind') != 'goods' or mine[0].get('cost') != UNIT_GOODS_COST:
        raise sn.Refuse('cost_unit_bound_drift')
    goods = [u for u in units if u.get('kind') == 'goods']
    if not all(_num(u.get('cost')) for u in goods):
        raise sn.Refuse('cost_goods_cost_absent')
    base = sum(u['cost'] for u in goods)
    future = math.ceil(spd * base * (HANDOFF_BUFFER_S + every) / 86400)
    fee = maroo.fees(price)['shop']
    net = price - fee - KNOWN_COST - due - future
    if not net > 0:
        raise sn.Refuse('cost_net_not_positive')
    return {'kind': 'fresh_due_upper_bound_handoff', 'shop_fee': fee, 'acquisition_paid_plus_gas': KNOWN_COST,
            'due_upper': due, 'storage_per_day': spd, 'goods_base': base, 'future_storage_upper': future,
            'buffer_s': HANDOFF_BUFFER_S + every, 'net': net, 'disclosure': 'UNVERIFIED allocation: ' + COST_DISCLOSURE}


def provide_price(root, sku, unit, grade, now, mode):
    """Runs the ORIGINAL native price consumer (price_reader.state) over root's original producer artifacts. No manual or
    default price, no TTL renewal; read-only (artifact publication=False)."""
    if (sku, unit, grade) != (SKU, UNIT, GRADE):
        raise sn.Refuse('price_sku_unit_grade_mismatch')
    pf = sn.price_facts(root, sku, unit, grade, now)
    if (pf['proposal_unit'], pf['proposal_grade'], pf['bound_unit']) != (unit, grade, unit):
        raise sn.Refuse('price_sku_unit_grade_mismatch')
    if pf['reader_mode'] != 'active' or pf['ttl_expired'] or type(pf['reader_price']) is not int:
        raise sn.Refuse('price_reader_not_active')
    if pf['reader_price'] != pf['proposal_price']:
        raise sn.Refuse('price_reader_disagrees')
    return pf['reader_price'], {
        'kind': 'FIXTURE' if mode == 'fixture' else 'parent_fresh_official', 'consumer': 'price_reader.state (original)',
        'proposal_sha256': sn.sha(Path(root) / 'adaptive_price_proposal.json'),
        'bounds_sha256': sn.sha(Path(root) / 'adaptive_price_bounds.json'), 'generated_at': pf['proposal_generated_at'],
        'ttl_expires_at': pf['ttl_expires_at'], 'reader_mode': pf['reader_mode'], 'reader_price': pf['reader_price'],
        'artifact_publication': False}


def card_products(a):
    return [{'sku': a['sku'], 'unit': a['unit'], 'grade': a['grade'], 'price': a['price']}]


def read_claim(sd, unit):
    try:
        return _jl(Path(sd) / ('CLAIM_%s.json' % unit))
    except (OSError, ValueError):
        return None


def claim_unit(sd, unit, task):
    """Cross-process/cross-OS atomic claim (O_CREAT|O_EXCL). Never released, never stolen (no stale-lock logic)."""
    Path(sd).mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(Path(sd) / ('CLAIM_%s.json' % unit), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        c = read_claim(sd, unit)
        return 'own' if isinstance(c, dict) and c.get('task') == task else 'taken'
    try:
        os.write(fd, json.dumps({'unit': unit, 'task': task, 'pid': os.getpid(), 'at': time.time()}).encode())
        os.fsync(fd)
    finally:
        os.close(fd)
    return 'won'


def validate_activation(a, mode, now):
    """Problems list ([] = valid). Pure check; never writes. Authority is checked separately (verify_authority)."""
    p = []
    if not isinstance(a, dict) or a.get('schema') != SCHEMA:
        return ['schema']
    if (a.get('sku'), a.get('unit'), a.get('grade')) != (SKU, UNIT, GRADE):
        p.append('not_the_one_unit')
    if not (isinstance(a.get('activation_id'), str) and len(a['activation_id']) >= 16):
        p.append('activation_id')
    if type(a.get('price')) is not int or a['price'] <= 0:
        p.append('price')
    if not (isinstance(a.get('shop_url'), str) and a['shop_url'].startswith(('https://', 'http://'))):
        p.append('shop_url')
    ca, na = a.get('created_at'), a.get('not_after')
    if not (type(ca) in (int, float) and type(na) in (int, float) and 0 < na - ca <= MAX_TTL and ca - 60 <= now < na):
        p.append('ttl')
    src = a.get('price_source') if isinstance(a.get('price_source'), dict) else {}
    kind = src.get('kind')
    if not (isinstance(src.get('proposal_sha256'), str) and len(src['proposal_sha256']) == 64 and _num(src.get('ttl_expires_at'))
            and src.get('reader_price') == a.get('price')):
        p.append('price_source_binding')
    elif type(na) in (int, float) and na > src['ttl_expires_at']:
        p.append('ttl_renewal_beyond_price_ttl')
    if mode == 'fixture' and kind != 'FIXTURE':
        p.append('fixture_mode_requires_FIXTURE_price')
    if mode == 'production' and kind != 'parent_fresh_official':
        p.append('price_source_not_parent_fresh_official')
    if mode not in ('fixture', 'production'):
        p.append('mode')
    return p


''')

rep("                 poll=0.2):\n", "                 poll=0.2, authority_key=None):\n")
rep("        self.mode, self.clock, self.shop = mode, clock, shop\n",
    "        self.mode, self.clock, self.shop, self.authority_key = mode, clock, shop, authority_key\n")
rep("        p = validate_activation(a, self.mode, self.clock())\n",
    "        ctx = self.box.ctx\n        p = validate_activation(a, self.mode, self.clock())\n"
    "        p += verify_authority(a, self.authority_key, binding(self.root, ctx['addresses']['shop'], ctx.get('shop_url'),\n"
    "                              ctx['market'], (a.get('bind') or {}).get('generation')))\n"
    "        p += environment_problems(self.mode, self.root, ctx['market'])\n")
rep("""    def _refuse(self, why):
        self.refusals.append(why)
        return {'reply': 'sale refused: ' + why, 'state': 'rejected', 'data': {'refused': why}}""",
    """    def _refuse(self, why, **extra):
        self.refusals.append(why)
        return {'reply': 'sale refused: ' + why, 'state': 'rejected', 'data': dict(extra, refused=why)}

    def _journal(self, event, task, act, **kw):
        rec = dict(kw, event=event, task=task, unit=act['unit'], sku=act['sku'], grade=act['grade'], price=act['price'],
                   shop_url=act['shop_url'], activation_id=act['activation_id'], pid=os.getpid(), at=time.time())
        with open(self.dir / 'SIGN_JOURNAL.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps(rec) + '\\n'); f.flush(); os.fsync(f.fileno())

    def _journal_task(self, task):
        try:
            with open(self.dir / 'SIGN_JOURNAL.jsonl', encoding='utf-8') as f:
                return {r['event']: r for r in map(json.loads, filter(str.strip, f)) if r.get('task') == task}
        except OSError:
            return {}

    def _fresh_checks(self, unit, act):
        \"\"\"Fresh inventory/current C/cost bounds/price/source. Raises Refuse. Run before sign AND before handoff.\"\"\"
        inv = self._inventory()
        if not isinstance(inv, dict):
            raise sn.Refuse('inventory_unavailable')
        mine = [u for u in inv.get('units') or [] if isinstance(u, dict) and u.get('unit') == unit]
        if not mine:
            raise sn.Refuse('inventory_unit_absent')
        if mine[0].get('grade') != act['grade']:
            raise sn.Refuse('grade_mismatch')
        if self.box.ctx.get('shop_url') != act['shop_url']:
            raise sn.Refuse('shop_url_changed')
        src = act['price_source']
        if sn.sha(self.root / 'adaptive_price_proposal.json') != src['proposal_sha256']:
            raise sn.Refuse('price_source_drift')
        if not self.clock() < src['ttl_expires_at']:
            raise sn.Refuse('price_ttl_expired')
        cost = cost_check(inv, act['price'], unit)
        pf = sn.price_facts(self.root, act['sku'], unit, act['grade'], self.clock())
        if pf['reader_mode'] != 'active' or pf['reader_price'] != act['price']:
            raise sn.Refuse('price_reader_disagrees')
        return inv, cost""")
rep("""        if not (isinstance(d, dict) and set(d) <= {'sku', 'qty'}""", """        if not isinstance(d, dict):
            return self._refuse('unsupported_request')         # ordinary conversation: honest reject, never a fake sale
        if not (isinstance(d, dict) and set(d) <= {'sku', 'qty'}""")

between("        try:\n            inv = self._inventory()                    # fresh, immediately pre-sale", "def service_app(", '''        try:
            try:
                inv, cost = self._fresh_checks(unit, act)                      # fresh, immediately pre-sign
            except sn.Refuse as e:
                return self._refuse(str(e))
            prior = self._journal_task(task)
            if 'SIGNED' in prior:
                return self._refuse('task_already_signed', jwt_sha256=prior['SIGNED'].get('jwt_sha256'))
            held = read_claim(self.dir, unit)
            if held is not None:
                return self._refuse('unit_already_obligated' if held.get('task') != task else 'presign_unresolved_parent_review')
            sargs = {'task_id': task, 'data': {'sku': act['sku']}}
            try:
                sn.gate(self.root, inv, {act['sku']: unit}, sargs, self.shop, self.clock())   # dry-run before claim
            except sn.Refuse as e:
                return self._refuse(str(e))
            if claim_unit(self.dir, unit, task) != 'won':
                return self._refuse('unit_already_obligated')
            self._journal('PRESIGN', task, act, cost=cost, buyer_claim_unverified=a.get('claimed_from'))
            proxy = _NativeProxy(self.box, self.sdk_toolbox)
            try:
                v = sn.native_sale(proxy, self.root, inv, {act['sku']: unit}, sargs, self.shop,
                                   self.box.ctx['addresses']['shop'], self.clock())
            except sn.Refuse as e:
                self._journal('ABORTED_AFTER_CLAIM', task, act, why=str(e))  # claim kept: parent review, no auto-release
                return self._refuse(str(e))
            jwt = proxy.last['result']['data']['checkout_jwt']
            jsha = hashlib.sha256(jwt.encode()).hexdigest()
            if jsha != v['jwt_sha256']:
                self._journal('SIGNED_READBACK_MISMATCH', task, act, jwt_sha256=jsha)
                return self._refuse('jwt_readback_mismatch')
            self._journal('SIGNED', task, act, jwt_sha256=jsha, deadline=v['gate']['deadline'])
            with open(self.dir / 'SERVER_CAP_RECORD.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps({'task': task, 'buyer_claim': a.get('claimed_from'), 'buyer_claim_verified': False,
                                    'unit': unit, 'sku': act['sku'], 'grade': act['grade'], 'price': act['price'],
                                    'shop_url': act['shop_url'], 'activation_id': act['activation_id'], 'jwt_sha256': jsha,
                                    'deadline': v['gate']['deadline'], 'cost': cost, 'mode': self.mode,
                                    'at': time.time()}) + '\\n')
                f.flush(); os.fsync(f.fileno())
            try:
                _, cost2 = self._fresh_checks(unit, act)                      # immediately before JWT handoff
                if not self.is_open():
                    raise sn.Refuse('closed')
            except sn.Refuse as e:
                self._journal('HANDOFF_WITHHELD', task, act, why=str(e), jwt_sha256=jsha)
                return self._refuse('handoff_withheld:' + str(e))
            self._journal('HANDOFF', task, act, jwt_sha256=jsha, cost=cost2)
            return {'reply': 'checkout issued', 'state': 'completed',
                    'data': {'checkout_jwt': jwt, 'unit': unit, 'sku': act['sku'], 'grade': act['grade'], 'price': act['price']}}
        finally:
            with self._lock:
                self._inflight.discard(unit)


''')

between("def service_app(", "# --- CLI (parent)", '''def service_app(hold_app_factory, root, name, mind, box, public, runtime):
    """HOLD app; POST reaches the ORIGINAL agent_app only while the runtime is open. While open, the GET card is the
    ORIGINAL dynamic card (identity/interfaces/wallets) with products = the one activated SKU and a typed skill."""
    hold = hold_app_factory(root, name, mind, box, public)
    orig = getattr(hold, 'original_app', None)

    async def app(scope, receive, send):
        http = scope.get('type') == 'http'
        if http and scope.get('method') == 'POST' and orig is not None and runtime.is_open():
            return await orig(scope, receive, send)
        if (http and scope.get('method') == 'GET' and scope.get('path') == '/.well-known/agent-card.json'
                and orig is not None and runtime.is_open()):
            start, chunks = {}, []

            async def cap(m):
                if m.get('type') == 'http.response.start':
                    start.update(m)
                elif m.get('type') == 'http.response.body':
                    chunks.append(m.get('body', b''))
            await orig(scope, receive, cap)
            c = json.loads(b''.join(chunks) or b'{}')
            act = runtime.activation
            c['products'] = card_products(act)
            c['skills'] = [s for s in c.get('skills') or [] if isinstance(s, dict) and s.get('id') != SERVICE_TOOL] + [{
                'id': SERVICE_TOOL, 'name': 'buy ' + act['sku'], 'tags': ['checkout'],
                'description': ('Send a data part {"sku": "%s"} (qty 1). Returns a signed checkout_jwt for unit %s grade %s at '
                                '%d credits; then open your own clearing order. Text conversation is not supported.')
                               % (act['sku'], act['unit'], act['grade'], act['price']),
                'inputSchema': {'type': 'object', 'required': ['sku'], 'additionalProperties': False,
                                'properties': {'sku': {'const': act['sku']}, 'qty': {'const': 1}}}}]
            body = json.dumps(c).encode()
            for m in ({'type': 'http.response.start', 'status': 200,
                       'headers': [(b'content-type', b'application/json'), (b'content-length', str(len(body)).encode())]},
                      {'type': 'http.response.body', 'body': body}):
                await send(m)
            return
        return await hold(scope, receive, send)
    return app


class _RejectMind:
    """Fixture serve only: anything not routed to the sale tool is honestly rejected (no model, no fake sale)."""
    def deliver(self, ev):
        ev.answer = {'reply': 'this shop only sells the activated SKU via a data part {"sku": ...}', 'state': 'rejected'}
        ev.done.set()
        return ev


def serve_fixture(act, key, sd, cfg):
    """Actually starts the HTTP service (HOLD composition over throwaway HOLD subclasses, global SDK untouched) and blocks
    until the runtime closes (rollback/expiry). Ephemeral wallet from a fixture file; fake/official market per cfg."""
    import agent_kit
    import hold_maintenance as hm
    root = Path(cfg['root'])
    envp = environment_problems('fixture', root, cfg['market'])
    HoldSigner = type('HoldSigner', (agent_kit.Signer,), {}); HoldSigner.do = hm._patch_signer_do(HoldSigner)
    HoldToolbox = type('HoldToolbox', (agent_kit.Toolbox,), {}); HoldToolbox.__init__ = hm._patch_toolbox_init(HoldToolbox)
    ref = {}
    wallet = maroo.Wallet.from_hex(Path(cfg['wallet_hex_file']).read_text().strip())
    signer = service_signer_class(HoldSigner, agent_kit.Signer, ref)({'shop': wallet}, root)
    url = act.get('shop_url')
    box = HoldToolbox(root, {'signer': signer, 'market': cfg['market'], 'name': cfg['shop'], 'shop_url': url,
                             'tokens': {'shop': cfg['token']}, 'addresses': {'shop': wallet.address}})
    _wj(sd / 'SALE_SERVICE_ACTIVATION.json', act)
    rt = SaleRuntime(box, agent_kit.Toolbox, root, sd, 'fixture', shop=cfg['shop'], authority_key=key)
    ref['rt'] = rt
    p = envp or rt.load()
    if p:
        return 4, {'cmd': 'start', 'state': 'HOLD', 'problems': p}
    agent_kit.serve(service_app(hm._patch_agent_app(agent_kit.agent_app), root, cfg['shop'], _RejectMind(), box, [url], rt),
                    cfg['port'])
    for _ in range(200):
        try:
            urllib.request.urlopen(url + '/.well-known/agent-card.json', timeout=2).read(); break
        except Exception:
            time.sleep(0.1)
    _wj(sd / 'READY.json', {'pid': os.getpid(), 'port': cfg['port'], 'activation_id': act['activation_id'], 'mode': 'fixture'})
    print(json.dumps({'cmd': 'start', 'state': 'SERVING', 'mode': 'fixture', 'pid': os.getpid()}), flush=True)
    rt._stop.wait()
    time.sleep(0.3)
    return 0, {'cmd': 'start', 'state': 'CLOSED', 'obligations_preserved': rt.obligation_count()}


''')

between("def main(argv=None):", "if __name__ == '__main__':", '''def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['start', 'rollback', 'status', 'provide-price'])
    ap.add_argument('--state-dir', default=str(STATE_DIR))
    ap.add_argument('--mode', default='production', choices=['production', 'fixture'])
    ap.add_argument('--activation', help='parent-signed activation JSON (start)')
    ap.add_argument('--authority-key-file', help='parent-only private HMAC key file (start)')
    ap.add_argument('--fixture-config', help='fixture serve config (ephemeral wallet file, fake market)')
    ap.add_argument('--root', help='provide-price: price root (clone or Root, read-only)')
    ap.add_argument('--activation-id', default='*')
    ap.add_argument('--wait', type=float, default=10.0)
    a = ap.parse_args(argv)
    sd = Path(a.state_dir)
    sd.mkdir(parents=True, exist_ok=True)
    if a.cmd == 'provide-price':
        try:
            price, src = provide_price(a.root or sn.ROOT, SKU, UNIT, GRADE, time.time(), a.mode)
        except sn.Refuse as e:
            print(json.dumps({'cmd': 'provide-price', 'state': 'REFUSED', 'why': str(e)}))
            return 4
        print(json.dumps({'cmd': 'provide-price', 'price': price, 'price_source': src}))
        return 0
    if a.cmd == 'rollback':
        import secrets
        nonce = secrets.token_hex(8)
        _wj(sd / 'REVOCATION.json', {'activation_id': a.activation_id, 'nonce': nonce, 'pid': os.getpid(), 'at': time.time()})
        t0, ack = time.time(), None
        while time.time() - t0 < a.wait:
            try:
                ack = _jl(sd / 'REVOCATION_ACK.json')
            except (OSError, ValueError):
                ack = None
            if isinstance(ack, dict) and ack.get('revocation_nonce') == nonce and ack.get('closed') is True:
                break
            ack = None
            time.sleep(0.1)
        print(json.dumps({'cmd': 'rollback', 'revocation_written': True, 'rollback_pid': os.getpid(),
                          'runtime_ack': bool(ack), 'runtime_pid': (ack or {}).get('runtime_pid'),
                          'obligations_preserved': (ack or {}).get('obligations_preserved'),
                          'note': 'stops NEW issuance only; already-issued JWTs are not revoked'}))
        return 0 if ack else 5        # 5 = written (sticky HOLD) but no loaded runtime acknowledged
    if a.cmd == 'status':
        print(json.dumps({'cmd': 'status', 'activation_present': (sd / 'SALE_SERVICE_ACTIVATION.json').exists(),
                          'revocation_present': (sd / 'REVOCATION.json').exists()}))
        return 0
    key = None
    if a.authority_key_file:
        try:
            key = Path(a.authority_key_file).read_bytes()
        except OSError:
            key = None
    try:
        act = _jl(a.activation) if a.activation else None
    except (OSError, ValueError):
        act = None
    p = ['no_parent_activation'] if act is None else validate_activation(act, a.mode, time.time())
    if not key:
        p.append('authority_key_absent')
    if not p and a.mode == 'production':
        # The production composition must run inside the parent's PARENT_HOLD_LAUNCH bootstrap (bootstrap_hold + the
        # decision transport actor) so the real wallet/ctx exist; that injection seam is not wired from this CLI.
        p.append('production_serve_requires_parent_hold_launch_composition')
    if p:
        print(json.dumps({'cmd': 'start', 'state': 'HOLD', 'problems': p}))
        return 4
    if not a.fixture_config:
        print(json.dumps({'cmd': 'start', 'state': 'HOLD', 'problems': ['fixture_config_absent']}))
        return 4
    rc, out = serve_fixture(act, key, sd, _jl(a.fixture_config))
    print(json.dumps(out), flush=True)
    return rc


''')
P.write_text(s, encoding='utf-8')
print('spliced', P)
