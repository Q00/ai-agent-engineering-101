"""One-shot source patch for GAS_PREFLIGHT (owner_batch.py + native_transport.py). Exact-once replacements."""
from pathlib import Path
import sys

HERE = Path(sys.argv[1])


def patch(name, pairs):
    p = HERE / name
    s = p.read_text(encoding='utf-8')
    for a, b in pairs:
        assert s.count(a) == 1, (name, a[:80])
        s = s.replace(a, b)
    p.write_text(s, encoding='utf-8')


NT = [
("import sqlite3\nimport time\n", "import re\nimport sqlite3\nimport sys\nimport time\n"),
("gbg = _gbg()\n", '''gbg = _gbg()
_grs = importlib.util.spec_from_file_location('owner_batch_gas_receipts', HERE / 'gas_receipts.py')
grc = importlib.util.module_from_spec(_grs)
_grs.loader.exec_module(grc)
KIT_SCRIPTS = ROOT.parents[2] / 'scripts/round4'
# ---- GAS_PREFLIGHT: exact official maroo.pay gas algorithm, pinned (sources of maroo.pay/rpc/_result/_body)
PAY_ALGO_FUNCS = ('pay', 'rpc', '_result', '_body')
PAY_ALGO_SHA256 = '__PIN__'
PAY_ALGO_ANCHORS = ('tx = {"from": wallet.address, "to": to, "value": hex(wei), "data": "0x" + data.hex()}',
                    'gas = int(rpc("eth_estimateGas", tx), 16)', '"gas": gas * 12 // 10',
                    '"gasPrice": int(rpc("eth_gasPrice"), 16)}).raw_transaction')
NORMALIZE_CAP_WEI = 100 * 10**18
_HEXQ = re.compile(r'0x[0-9a-fA-F]{1,64}')
'''),
("class TransportHalt(Exception):\n    pass\n", '''class TransportHalt(Exception):
    pass


class GasPreflightRejected(TransportHalt):
    """Stable reason code only (never remote/exception text) + allowlisted numeric metadata."""
    def __init__(self, code, meta=None):
        super().__init__(code)
        self.code, self.meta = code, dict(meta or {})


def _maroo():
    if 'maroo' not in sys.modules and str(KIT_SCRIPTS) not in sys.path:
        sys.path.append(str(KIT_SCRIPTS))
    import maroo
    return maroo


def pay_algorithm_sha(m):
    import inspect
    try:
        srcs = [inspect.getsource(getattr(m, f)) for f in PAY_ALGO_FUNCS]
    except (AttributeError, OSError, TypeError):
        raise GasPreflightRejected('pay_algorithm_drift') from None
    if not all(srcs[0].count(a) == 1 for a in PAY_ALGO_ANCHORS):
        raise GasPreflightRejected('pay_algorithm_drift')
    return hashlib.sha256('\\n\\0'.join(srcs).encode()).hexdigest()


def _rpc_int(m, *call):
    try:
        v = m.rpc(*call)
    except Exception:
        raise GasPreflightRejected('rpc_unavailable') from None
    if not (isinstance(v, str) and _HEXQ.fullmatch(v)) or int(v, 16) <= 0:
        raise GasPreflightRejected('rpc_malformed')
    return int(v, 16)


def gas_preflight(m, shop_address, q, max_gas_wei):
    """Read-only: mirrors official maroo.pay EXACTLY (canonical estimate tx, gas = estimate*12//10, legacy
    eth_gasPrice) for the SAME quote's pay object, BEFORE admission. No quote, no sign, no sendRaw. The SDK
    re-estimates at signing, so BatchLedger.sign keeps its guard; this does not eliminate future UNKNOWN."""
    if pay_algorithm_sha(m) != PAY_ALGO_SHA256:
        raise GasPreflightRejected('pay_algorithm_drift')
    if not isinstance(shop_address, str) or m.normalize_address(shop_address) != shop_address:
        raise GasPreflightRejected('shop_address_noncanonical')
    try:
        p = q['pay']
        to, wei, data = p['to'], int(p['wei']), bytes.fromhex(p['data'].removeprefix('0x'))
        if not (type(max_gas_wei) is int and max_gas_wei >= 0 and isinstance(to, str) and wei >= 0):
            raise ValueError
    except (KeyError, TypeError, ValueError, AttributeError):
        raise GasPreflightRejected('quote_pay_malformed') from None
    tx = {"from": shop_address, "to": to, "value": hex(wei), "data": "0x" + data.hex()}     # == maroo.pay
    est = _rpc_int(m, "eth_estimateGas", tx)
    price = _rpc_int(m, "eth_gasPrice")
    gas = est * 12 // 10
    r = dict(estimate_tx=tx, estimate=est, gas=gas, max_fee=price, value=wei, fee_bound=gas * price,
             total_wei=wei + gas * price, max_gas_wei=max_gas_wei, sdk_pay_sha256=PAY_ALGO_SHA256)
    meta = {k: r[k] for k in ('estimate', 'gas', 'max_fee', 'value', 'fee_bound', 'total_wei', 'max_gas_wei')}
    if r['fee_bound'] > max_gas_wei:
        raise GasPreflightRejected('gas_bound_above_max_gas_wei', meta)
    if r['total_wei'] > NORMALIZE_CAP_WEI:
        raise GasPreflightRejected('total_above_cap', meta)
    return r


def owned_code_sha():
    return hashlib.sha256(b''.join(hashlib.sha256((HERE / n).read_bytes()).digest()
                                   for n in ('native_transport.py', 'gas_receipts.py'))).hexdigest()


def _tx_meta(tx):
    """Normalize failed early: only allowlisted int metadata that is actually present."""
    tx = tx if isinstance(tx, dict) else {}
    pick = {'gas': tx.get('gas'), 'max_fee': tx.get('gasPrice', tx.get('maxFeePerGas')), 'value': tx.get('value')}
    return {k: v for k, v in pick.items() if type(v) is int and v >= 0}
'''),
("""                    credit_wei=c, native_source_sha256=self.src)   # identity: only the signer's actual tx
""", """                    credit_wei=c, native_source_sha256=self.src)   # identity: only the signer's actual tx

    def gas_preflight(self, q, max_gas_wei):
        \"\"\"Read-only gas bound for the SAME quote via the official kit address(role) + maroo.rpc.\"\"\"
        try:
            addr = self.k.address('shop')
        except Exception:
            raise GasPreflightRejected('shop_address_unavailable') from None
        return gas_preflight(_maroo(), addr, q, max_gas_wei)
"""),
("""    def __init__(self, db_path, clock=time.time, timeout=2.0):
        self.db_path, self.clock, self.timeout = str(db_path), clock, timeout

    def sign(self, account, tx, expect=None):
        t = gbg.normalize(tx, cap_wei=100 * 10**18)
        if expect is None:
            raise gbg.GuardRejected('batch signer requires the kit.pay request')
        to, wei, data = expect
        if not isinstance(to, str) or to.lower() != t.to.lower() or type(wei) is not int or wei != t.value \\
                or bytes(data) != t.data:
            raise gbg.GuardRejected('transaction does not match the kit.pay request')
""", """    def __init__(self, db_path, clock=time.time, timeout=2.0, receipt_dir=None):
        self.db_path, self.clock, self.timeout, self.receipt_dir = str(db_path), clock, timeout, receipt_dir

    def _reject(self, code, msg, qid=None, src=None, **meta):
        \"\"\"Before-sign rejection: persist an immutable diagnostic receipt first; fail closed if it cannot.\"\"\"
        try:
            try:
                sdk = pay_algorithm_sha(_maroo())
            except Exception:
                sdk = None
            grc.write('before_sign', code, root=self.receipt_dir, quote_id=grc.clean_qid(qid),
                      native_source_sha256=src if isinstance(src, str) and len(src) == 64 else None,
                      sdk_pay_sha256=sdk, owned_code_sha256=owned_code_sha(), **meta)
        except Exception:
            return gbg.GuardRejected(f'batch signer: {code}; diagnostic receipt unpersisted')
        return msg if isinstance(msg, BaseException) else gbg.GuardRejected(msg)

    def sign(self, account, tx, expect=None):
        try:
            t = gbg.normalize(tx, cap_wei=NORMALIZE_CAP_WEI)
        except gbg.GuardRejected as e:
            raise self._reject('normalize_rejected', e, **_tx_meta(tx)) from None
        tm = dict(gas=t.gas, max_fee=t.max_fee, value=t.value, total_wei=t.total_wei)
        if expect is None:
            raise self._reject('no_kit_pay_request', 'batch signer requires the kit.pay request', **tm)
        to, wei, data = expect
        if not isinstance(to, str) or to.lower() != t.to.lower() or type(wei) is not int or wei != t.value \\
                or bytes(data) != t.data:
            raise self._reject('kit_pay_request_mismatch', 'transaction does not match the kit.pay request', **tm)
"""),
("""b.data_hex, b.native_source_sha256 "
""", """b.data_hex, b.native_source_sha256, "
                    "u.quote_id "
"""),
("""                    raise gbg.GuardRejected(f'batch signer: {len(rows)} admitted unsigned units (need exactly 1)')
                uid, credits, reserved, b_to, b_wei, b_data, src = rows[0]
                if t.to.lower() != b_to or str(t.value) != b_wei or '0x' + t.data.hex() != b_data \\
                        or t.value != int(credits) * CREDIT_WEI:
                    raise gbg.GuardRejected('batch signer: recipient/value/calldata differ from the admitted quote')
                if t.total_wei > int(reserved):
                    raise gbg.GuardRejected(f'batch signer: value + gas x max fee {t.total_wei} above reserved '
                                            f'{reserved}')
""", """                    raise self._reject('admitted_unit_count', f'batch signer: {len(rows)} admitted unsigned units '
                                       f'(need exactly 1)', **tm)
                uid, credits, reserved, b_to, b_wei, b_data, src, qid = rows[0]
                if t.to.lower() != b_to or str(t.value) != b_wei or '0x' + t.data.hex() != b_data \\
                        or t.value != int(credits) * CREDIT_WEI:
                    raise self._reject('admitted_quote_mismatch', 'batch signer: recipient/value/calldata differ '
                                       'from the admitted quote', qid, src, **tm)
                if t.total_wei > int(reserved):
                    raise self._reject('reserved_exceeded', f'batch signer: value + gas x max fee {t.total_wei} '
                                       f'above reserved {reserved}', qid, src, reserved_wei=int(reserved), **tm)
"""),
("""                raise gbg.GuardRejected(f'batch signer: {e}') from None""",
 """                raise self._reject('intent_integrity', f'batch signer: {e}', **tm) from None"""),
("def batch_signer(base, db_path, clock=time.time):", "def batch_signer(base, db_path, clock=time.time, receipt_dir=None):"),
("            self.batch_ledger = BatchLedger(db_path, clock)",
 "            self.batch_ledger = BatchLedger(db_path, clock, receipt_dir=receipt_dir)"),
]

OB = [
("HOLD_SOURCES = ('owner_batch.py', 'native_transport.py')",
 "HOLD_SOURCES = ('owner_batch.py', 'native_transport.py', 'gas_receipts.py')   # gas_receipts: GAS_PREFLIGHT"),
("              clock=time.time, acquisition_mode=SELL_READY, hold_approval=None, catalog_snapshot=None):",
 "              clock=time.time, acquisition_mode=SELL_READY, hold_approval=None, catalog_snapshot=None,\n"
 "              gas_receipt_dir=None):"),
("""        try:
            uid = _admit(con, lease_id, decision_id, idx, d['sku'], q, max_gas_wei, clock())
""", """        if native:                                   # GAS_PREFLIGHT: read-only, same quote, before admission
            _gas_preflight(kit, q, max_gas_wei, gas_receipt_dir, clock)
        try:
            uid = _admit(con, lease_id, decision_id, idx, d['sku'], q, max_gas_wei, clock())
"""),
("""def run_batch(con, kit, decision_id, *,""", """def _gas_preflight(kit, q, max_gas_wei, receipt_dir, clock):
    \"\"\"Native kits MUST expose gas_preflight (fail closed otherwise). Rejection => immutable task-local receipt
    (outside the financial ledger) and Halt BEFORE any batch unit / intent / sign / pay. Approved max_gas_wei and the
    original 100 all-in cap are unchanged; the signer guard still re-checks the actual signing-time gas.\"\"\"
    f = getattr(kit, 'gas_preflight', None)
    if not callable(f):
        raise Halt('gas_preflight:unavailable')
    try:
        pf = f(q, max_gas_wei)
    except nt.GasPreflightRejected as e:
        try:
            nt.grc.write('preflight_before_admission', e.code, root=receipt_dir, clock=clock,
                         quote_id=nt.grc.clean_qid(q.get('qid')), native_source_sha256=q.get('native_source_sha256')
                         if isinstance(q.get('native_source_sha256'), str) and len(q['native_source_sha256']) == 64
                         else None, sdk_pay_sha256=nt.PAY_ALGO_SHA256, owned_code_sha256=nt.owned_code_sha(),
                         **{k: e.meta[k] for k in ('estimate', 'gas', 'max_fee', 'value', 'fee_bound', 'total_wei',
                                                   'max_gas_wei') if k in e.meta})
        except Exception:
            raise Halt(f'gas_preflight:{e.code}:receipt_unpersisted') from None
        raise Halt(f'gas_preflight:{e.code}') from None
    except Exception:
        raise Halt('gas_preflight:error') from None
    if not (isinstance(pf, dict) and pf.get('max_gas_wei') == max_gas_wei and type(pf.get('fee_bound')) is int
            and 0 < pf['fee_bound'] <= max_gas_wei and pf.get('total_wei') == pf.get('value', -1) + pf['fee_bound']
            and pf.get('value') == q['total'] * CREDIT_WEI):
        raise Halt('gas_preflight:result_mismatch')
    return pf


def run_batch(con, kit, decision_id, *,"""),
]

patch('native_transport.py', NT)
patch('owner_batch.py', OB)
print('patched')
