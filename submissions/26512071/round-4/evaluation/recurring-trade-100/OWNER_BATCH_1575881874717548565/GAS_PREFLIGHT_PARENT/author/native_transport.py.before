"""Owner batch native execution transport (CORRECTION_BRIEF items 1, 2, 6) — STAGED, nothing provisioned.

Replaces the invented kit.quote/kit.pay(qid)/kit.confirm(qid) API with the exact native wire protocol of the
hash-pinned frozen body tools/.deprecated/safe_restock_100@5/logic.py (sha256 bcb86da0...):
  quote   : POST /api/supply {sku, qty:1} (Bearer k.token('shop')) -> HTTP 402 {quote,total,goods,storage,fees,
            forum_fees,pay:{to,wei,data},units:[...]}
  pay     : k.pay(to, int(wei), data, role='shop')   -- the SAME quote's pay object; never quotes again
  confirm : POST /api/supply {quote: qid, tx_hash}   -- same quote id; then GET /api/inventory for the exact unit
The deadline arithmetic is the repaired form already applied by tools/safe_restock_100/logic.py (floor(min(rawexp,
now+120)), finite only).

BatchLedger/batch_signer: the signing side. Wraps the OFFICIAL agent_kit Signer.do -> maroo.pay with a call-local
account proxy (gas_budget_guard._ScopedWallet) whose sign_transaction normalizes the actual transaction with
gas_budget_guard.normalize, binds it to the admitted unit's quote pay object, checks actual value + gas x max fee
against the unit reservation in the SAME sqlite, and persists the immutable intent row BEFORE asking the real key to
sign; the signed hash is persisted before maroo.pay may broadcast. Any failure after the intent row leaves the unit
presign => UNKNOWN => the whole ledger halts (no retry).
"""
import hashlib
import importlib.util
import math
from pathlib import Path
import sqlite3
import time

from eth_account import Account
from eth_utils import keccak

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CREDIT_WEI = 10**15
NATIVE_ARCHIVE = ROOT / 'tools/.deprecated/safe_restock_100@5/logic.py'
NATIVE_ARCHIVE_SHA256 = 'bcb86da03c15512ea1fbb8a24606963bc428d6b05e9f94c9f496b04d6953bc8c'
NATIVE_WIRE_ANCHORS = ("post('/api/supply',json={'sku':sku,'qty':1},headers=h)",
                       "k.pay(to,int(wei),data,role='shop')",
                       "post('/api/supply',json={'quote':qid,'tx_hash':tx},headers=h)",
                       "get('/api/inventory',headers=h)")
BATCH_TOOL = 'owner_batch_oneoff'          # server-owned cap tool identity that selects this ledger


def _gbg():
    spec = importlib.util.spec_from_file_location('owner_batch_gas_budget_guard', ROOT / 'gas_budget_guard.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


gbg = _gbg()


class TransportHalt(Exception):
    pass


def native_source_sha():
    """Pin: the native body bytes must be the frozen archive and still contain every wire anchor we mirror."""
    raw = NATIVE_ARCHIVE.read_bytes()
    h = hashlib.sha256(raw).hexdigest()
    if h != NATIVE_ARCHIVE_SHA256:
        raise TransportHalt('native_archive_hash_mismatch')
    src = raw.decode('utf-8')
    for a in NATIVE_WIRE_ANCHORS:
        if src.count(a) < 1:
            raise TransportHalt(f'native_anchor_missing:{a}')
    return h


def _isint(v, lo=0):
    return type(v) is int and v >= lo


# ---------------------------------------------------------------- pay binding + tx intent schema (additive only)
SCHEMA = [
    """create table if not exists batch_pay_bindings(unit_id integer primary key references batch_units(id),
        quote_id text not null unique, to_addr text not null, wei text not null, data_hex text not null,
        native_source_sha256 text not null, created real not null)""",
    """create table if not exists batch_tx_intents(unit_id integer primary key references batch_units(id),
        address text not null, chain_id integer not null, nonce text not null, to_addr text not null,
        value text not null, gas text not null, fee_kind text not null, max_fee text not null,
        priority_fee text not null, data_hex text not null, total_wei text not null, preimage text not null,
        preimage_sha256 text not null, native_source_sha256 text not null,
        status text not null check(status in ('presign', 'signed')), signed_hash text unique, created real not null,
        signed_at real, unique(address, chain_id, nonce))""",
    "create trigger if not exists batch_pay_bindings_no_update before update on batch_pay_bindings "
    "begin select raise(abort, 'immutable'); end",
    "create trigger if not exists batch_pay_bindings_no_delete before delete on batch_pay_bindings "
    "begin select raise(abort, 'immutable'); end",
    "create trigger if not exists batch_tx_intents_no_delete before delete on batch_tx_intents "
    "begin select raise(abort, 'immutable'); end",
    # every column frozen except status / signed_hash / signed_at, and only presign -> signed once
    """create trigger if not exists batch_tx_intents_one_transition before update on batch_tx_intents when not (
        old.status = 'presign' and new.status = 'signed' and old.signed_hash is null and new.signed_hash is not null
        and new.signed_at is not null and new.unit_id is old.unit_id and new.address is old.address
        and new.chain_id is old.chain_id and new.nonce is old.nonce and new.to_addr is old.to_addr
        and new.value is old.value and new.gas is old.gas and new.fee_kind is old.fee_kind
        and new.max_fee is old.max_fee and new.priority_fee is old.priority_fee and new.data_hex is old.data_hex
        and new.total_wei is old.total_wei and new.preimage is old.preimage
        and new.preimage_sha256 is old.preimage_sha256 and new.native_source_sha256 is old.native_source_sha256
        and new.created is old.created) begin select raise(abort, 'immutable'); end""",
]


def ensure_schema(con):
    for s in SCHEMA:
        con.execute(s)


def bind_pay(con, unit_id, q, now):
    """Called INSIDE the admission transaction: freezes the quote's exact pay object to the admitted unit."""
    p = q['pay']
    con.execute('insert into batch_pay_bindings values (?,?,?,?,?,?,?)',
                (unit_id, q['qid'], p['to'].lower(), p['wei'], p['data'].lower(), q['native_source_sha256'], now))


# ---------------------------------------------------------------- tool side: NativeKit (official tool kit adapter)
class NativeKit:
    """Adapter over the official tool kit (k.token / k.market / k.pay) speaking the native supply protocol."""
    native = True

    def __init__(self, k, http, clock=time.time):
        self.k, self.http, self.clock = k, http, clock
        self.src = native_source_sha()
        self._h = None

    def _headers(self):
        if self._h is None:
            self._h = {'authorization': 'Bearer ' + self.k.token('shop')}
        return self._h

    def _credit_wei(self):
        c = self.http.get(self.k.market + '/api/chain').json()['credit_wei']
        if not _isint(c, 1):
            raise TransportHalt('currency_mismatch')
        return c

    def quote(self, sku):
        c = self._credit_wei()
        r = self.http.post(self.k.market + '/api/supply', json={'sku': sku, 'qty': 1}, headers=self._headers())
        if r.status_code != 402:
            raise TransportHalt(f'supply_closed:{r.status_code}')
        b = r.json()
        now = int(self.clock())
        try:
            total, goods, storage, pay, qid = b['total'], b['goods'], b['storage'], b['pay'], b['quote']
            if not (_isint(total) and _isint(goods, 1) and _isint(storage)):
                raise TransportHalt('fee_mismatch')
            fees = sum(b[x] for x in ('fees', 'forum_fees') if _isint(b.get(x)))
            if total != goods + storage + fees:
                raise TransportHalt('fee_mismatch')
            u = b['units'][0]
            if not isinstance(u, dict) or u.get('sku') != sku:
                raise TransportHalt('fee_mismatch')
            rawexp = b.get('expires_at', now + 120)
            if type(rawexp) not in (int, float) or isinstance(rawexp, bool) or not math.isfinite(rawexp):
                raise TransportHalt('fee_mismatch')
            deadline = math.floor(min(rawexp, now + 120))
            if deadline <= now:
                raise TransportHalt('fee_mismatch')
            to, data, wei = pay['to'], pay['data'], str(total * c)
            if pay.get('wei') != wei or not isinstance(to, str) or len(to) != 42 or not to.startswith('0x') \
                    or not isinstance(data, str) or not data.startswith('0x') or len(data) % 2:
                raise TransportHalt('currency_mismatch')
            if not isinstance(qid, str) or not qid:
                raise TransportHalt('fee_mismatch')
        except (KeyError, IndexError, TypeError, AttributeError):
            raise TransportHalt('fee_mismatch') from None
        return dict(qid=qid, total=total, deadline=deadline, unit=dict(u), pay=dict(to=to, wei=wei, data=data),
                    credit_wei=c, native_source_sha256=self.src)   # identity: only the signer's actual tx

    def pay(self, q):
        """Exactly the quote's pay object; never re-quotes."""
        p = q['pay']
        return self.k.pay(p['to'], int(p['wei']), p['data'], role='shop')

    def confirm(self, q, tx):
        cr = self.http.post(self.k.market + '/api/supply', json={'quote': q['qid'], 'tx_hash': tx},
                            headers=self._headers())
        if cr.status_code >= 400:
            raise TransportHalt(f'confirm_rejected:{cr.status_code}')
        try:
            body = cr.json()
        except Exception:
            body = None
        inv = self.http.get(self.k.market + '/api/inventory', headers=self._headers())
        units = inv.json().get('units', []) if inv.status_code == 200 else []
        want = q['unit'].get('unit')
        hit = [x for x in units if isinstance(x, dict) and x.get('unit') == want and x.get('sku') == q['unit']['sku']]
        if len(hit) != 1:
            raise TransportHalt('inventory_not_reflected')
        x = hit[0]
        return dict(qid=q['qid'], unit=x.get('unit'), sku=x.get('sku'), grade=x.get('grade'),
                    expires_at=x.get('expires_at'), cost=q['total'], confirm_body=body, inventory_unit=x)


# ---------------------------------------------------------------- runtime side: batch signer ledger
class BatchLedger:
    """ledger.sign(account, tx, expect) contract of gas_budget_guard._ScopedAccount, bound to the batch sqlite."""

    def __init__(self, db_path, clock=time.time, timeout=2.0):
        self.db_path, self.clock, self.timeout = str(db_path), clock, timeout

    def sign(self, account, tx, expect=None):
        t = gbg.normalize(tx, cap_wei=100 * 10**18)
        if expect is None:
            raise gbg.GuardRejected('batch signer requires the kit.pay request')
        to, wei, data = expect
        if not isinstance(to, str) or to.lower() != t.to.lower() or type(wei) is not int or wei != t.value \
                or bytes(data) != t.data:
            raise gbg.GuardRejected('transaction does not match the kit.pay request')
        con = sqlite3.connect(self.db_path, timeout=self.timeout, isolation_level=None)
        try:
            con.execute('begin immediate')
            try:
                rows = con.execute(
                    "select u.id, u.credits, u.total_wei, b.to_addr, b.wei, b.data_hex, b.native_source_sha256 "
                    "from batch_units u join batch_pay_bindings b on b.unit_id = u.id where u.status = 'presign' "
                    "and u.address = 'native:shop' and u.chain_id = 0 and u.nonce = 'presign:' || u.quote_id "
                    "and not exists(select 1 from batch_tx_intents i where i.unit_id = u.id)").fetchall()
                if len(rows) != 1:
                    raise gbg.GuardRejected(f'batch signer: {len(rows)} admitted unsigned units (need exactly 1)')
                uid, credits, reserved, b_to, b_wei, b_data, src = rows[0]
                if t.to.lower() != b_to or str(t.value) != b_wei or '0x' + t.data.hex() != b_data \
                        or t.value != int(credits) * CREDIT_WEI:
                    raise gbg.GuardRejected('batch signer: recipient/value/calldata differ from the admitted quote')
                if t.total_wei > int(reserved):
                    raise gbg.GuardRejected(f'batch signer: value + gas x max fee {t.total_wei} above reserved '
                                            f'{reserved}')
                con.execute('insert into batch_tx_intents(unit_id, address, chain_id, nonce, to_addr, value, gas, '
                            'fee_kind, max_fee, priority_fee, data_hex, total_wei, preimage, preimage_sha256, '
                            'native_source_sha256, status, created) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                            (uid, account.address, t.chain_id, str(t.nonce), t.to.lower(), str(t.value), str(t.gas),
                             t.fee_kind, str(t.max_fee), str(t.priority_fee), '0x' + t.data.hex(),
                             str(t.total_wei), t.preimage(), t.preimage_sha256(), src, 'presign', self.clock()))
                # bind the ACTUAL normalized signer identity to the unit (cross-unique vs every route's ledger)
                con.execute('update batch_units set address = ?, chain_id = ?, nonce = ? where id = ?',
                            (account.address, t.chain_id, str(t.nonce), uid))
                con.execute('commit')
            except sqlite3.IntegrityError as e:
                if con.in_transaction:
                    con.execute('rollback')
                raise gbg.GuardRejected(f'batch signer: {e}') from None
            except BaseException:
                if con.in_transaction:
                    con.execute('rollback')
                raise
            # intent consumed forever from here; any failure leaves the unit presign => UNKNOWN
            signed = account.sign_transaction(t.to_sign())
            raw = bytes(signed.raw_transaction)
            h = '0x' + keccak(raw).hex()
            if bytes(signed.hash) != keccak(raw) or Account.recover_transaction(raw) != account.address:
                raise gbg.GuardUnavailable('signed transaction does not match the signer; do not broadcast')
            now = self.clock()
            con.execute('begin immediate')
            try:
                con.execute("update batch_tx_intents set status = 'signed', signed_hash = ?, signed_at = ? "
                            "where unit_id = ?", (h, now, uid))
                con.execute("update batch_units set status = 'signed', signed_hash = ?, signed_at = ? where id = ?",
                            (h, now, uid))
                con.execute('commit')
            except BaseException:
                if con.in_transaction:
                    con.execute('rollback')
                raise gbg.GuardUnavailable('signed hash not persisted; do not broadcast') from None
            return signed
        finally:
            con.close()


def batch_signer(base, db_path, clock=time.time):
    """Subclass of the official kit Signer: only cap tool BATCH_TOOL may pay, through the batch ledger; every other
    pay is delegated unchanged to `base` (which may itself be the existing gas-guarded Signer). sign_jwt is denied
    for BATCH_TOOL caps."""
    official = [k for k in base.__mro__ if 'do' in vars(k)][-1]     # the official agent_kit.Signer.do

    class Signer(base):
        owner_batch_signer = True

        def __init__(self, keys, root):
            super().__init__(keys, root)
            self.batch_ledger = BatchLedger(db_path, clock)

        def do(self, req):
            c = self.caps.get(req.get('cap'))
            if c is None or c.get('tool') != BATCH_TOOL:
                return super().do(req)
            if time.time() > c['until']:
                raise PermissionError('no wallet capability for this call')
            if req.get('op') != 'pay':
                raise gbg.GuardRejected('owner batch capability may only pay')
            if req.get('role') != 'shop':
                raise gbg.GuardRejected('owner batch: only the shop wallet may pay')
            if req.get('testing'):
                return official.do(self, req)
            try:
                expect = (req['to'], int(req['wei']), bytes.fromhex((req.get('data') or '').removeprefix('0x')))
            except (KeyError, TypeError, ValueError):
                raise gbg.GuardRejected('owner batch: malformed pay request') from None
            scoped = gbg._ScopedSigner(self.caps, {'shop': gbg._ScopedWallet(self.keys['shop'], self.batch_ledger,
                                                                             expect)})
            return official.do(scoped, req)
    Signer.__qualname__ = Signer.__name__ = 'OwnerBatchSigner'
    return Signer
