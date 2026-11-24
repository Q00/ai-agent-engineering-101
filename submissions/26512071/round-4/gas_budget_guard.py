"""Owned-runtime signing guard for the one authorized shop supply payment.

Payments still go through the standard kit.pay -> official Signer.do -> official maroo.pay path (estimate, nonce,
sign, broadcast, receipt). This module only sits between maroo.pay and the key: the shop wallet handed to maroo.pay
is a scoped proxy whose sign_transaction validates the exact payload, admits it against an immutable lifetime budget
persisted in SQLite, and only then asks the real account to sign. Integers only; no floats anywhere.
"""
from dataclasses import dataclass
import hashlib
import json
import re

ROLE = 'shop'
TOOL = 'safe_supply_one'
MANDATE_ID = 'sales-one-unit-20261124-v1'
CHAIN_ID = 450815                          # Maroo testnet (official maroo.CHAIN_ID default)
CAP_WEI = 20 * 10**18                      # 20 tOKRW lifetime = 20,000 credits at CREDIT_WEI = 10**15
ADDRESS = re.compile(r'0x[0-9a-fA-F]{40}')
HEX = re.compile(r'(0x)?([0-9a-fA-F]{2})*')
LEGACY = frozenset({'chainId', 'nonce', 'to', 'value', 'data', 'gas', 'gasPrice'})
EIP1559 = frozenset({'chainId', 'nonce', 'to', 'value', 'data', 'gas', 'maxFeePerGas', 'maxPriorityFeePerGas'})


class GuardRejected(PermissionError):
    """The payload or the call is outside the authority; nothing was signed."""


class GuardUnavailable(PermissionError):
    """The guard could not prove the budget (lock contention, DB failure); fail closed."""


def _int(tx, name, minimum=0):
    v = tx[name]
    if type(v) is not int or v < minimum:
        raise GuardRejected(f'{name} must be an integer >= {minimum}')
    return v


@dataclass(frozen=True)
class TxIntent:
    chain_id: int
    nonce: int
    to: str
    value: int
    data: bytes
    gas: int
    fee_kind: str                          # 'legacy' (gasPrice) or 'eip1559' (maxFeePerGas)
    max_fee: int
    priority_fee: int

    @property
    def total_wei(self):
        """The most this transaction can take from the wallet: value plus the full gas limit at the max fee."""
        return self.value + self.gas * self.max_fee

    def to_sign(self):
        """A fresh dict each call: what the real account signs."""
        tx = dict(chainId=self.chain_id, nonce=self.nonce, to=self.to, value=self.value, data=bytes(self.data),
                  gas=self.gas)
        if self.fee_kind == 'legacy':
            tx['gasPrice'] = self.max_fee
        else:
            tx.update(maxFeePerGas=self.max_fee, maxPriorityFeePerGas=self.priority_fee)
        return tx

    def preimage(self):
        """Canonical exact preimage; big integers as decimal strings."""
        return json.dumps(dict(chainId=str(self.chain_id), nonce=str(self.nonce), to=self.to.lower(),
                               value=str(self.value), data='0x' + self.data.hex(), gas=str(self.gas),
                               fee_kind=self.fee_kind, max_fee=str(self.max_fee), priority_fee=str(self.priority_fee),
                               total_wei=str(self.total_wei)), sort_keys=True, separators=(',', ':'))

    def preimage_sha256(self):
        return hashlib.sha256(self.preimage().encode()).hexdigest()


def normalize(tx):
    """Validate an exact sign_transaction payload and return a frozen copy; GuardRejected if anything is off."""
    if not isinstance(tx, dict):
        raise GuardRejected('transaction must be a dict')
    keys = frozenset(tx)
    if keys == LEGACY:
        kind = 'legacy'
    elif keys == EIP1559:
        kind = 'eip1559'
    else:
        raise GuardRejected('transaction fields are not exactly a legacy or an EIP-1559 transfer')
    if _int(tx, 'chainId') != CHAIN_ID:
        raise GuardRejected('wrong chain')
    to = tx['to']
    if not isinstance(to, str) or not ADDRESS.fullmatch(to):
        raise GuardRejected('to must be a 0x address')
    data = tx['data']
    if isinstance(data, (bytes, bytearray)):
        data = bytes(data)
    elif isinstance(data, str) and HEX.fullmatch(data):
        data = bytes.fromhex(data.removeprefix('0x'))
    else:
        raise GuardRejected('data must be bytes or hex')
    if kind == 'legacy':
        max_fee, prio = _int(tx, 'gasPrice'), 0
    else:
        max_fee, prio = _int(tx, 'maxFeePerGas'), _int(tx, 'maxPriorityFeePerGas')
        if prio > max_fee:
            raise GuardRejected('maxPriorityFeePerGas above maxFeePerGas')
    t = TxIntent(CHAIN_ID, _int(tx, 'nonce'), to, _int(tx, 'value'), data, _int(tx, 'gas', 1), kind, max_fee, prio)
    if t.total_wei > CAP_WEI:
        raise GuardRejected(f'value + gas x max fee = {t.total_wei} wei is above the {CAP_WEI} wei cap')
    return t


# --- the lifetime ledger: one authority, at most one intent, under <root>/.kit (fixed; never tool-selectable)

import sqlite3  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

from eth_account import Account  # noqa: E402
from eth_utils import keccak  # noqa: E402

DB_NAME = 'gas_budget_guard.sqlite3'
LOCK_TIMEOUT = 2.0                         # seconds of lock contention before failing closed
SCHEMA = """
create table if not exists authority(id integer primary key check(id = 1), mandate text not null, role text not null,
    tool text not null, chain_id integer not null, cap_wei text not null, created real not null);
create table if not exists intents(id integer primary key check(id = 1), mandate text not null, address text not null,
    chain_id integer not null, nonce text not null, to_addr text not null, value text not null, gas text not null,
    fee_kind text not null, max_fee text not null, priority_fee text not null, data_hex text not null,
    total_wei text not null, preimage text not null, preimage_sha256 text not null,
    status text not null check(status in ('presign', 'signed')), signed_hash text, created real not null,
    signed_at real);
create trigger if not exists authority_no_update before update on authority begin select raise(abort, 'immutable'); end;
create trigger if not exists authority_no_delete before delete on authority begin select raise(abort, 'immutable'); end;
create trigger if not exists intents_no_delete before delete on intents begin select raise(abort, 'immutable'); end;
create trigger if not exists intents_one_transition before update on intents
    when not (old.status = 'presign' and new.status = 'signed' and old.signed_hash is null
              and new.signed_hash is not null and new.id = old.id and new.address = old.address
              and new.preimage = old.preimage and new.preimage_sha256 = old.preimage_sha256
              and new.total_wei = old.total_wei and new.created = old.created)
    begin select raise(abort, 'immutable'); end;
"""
AUTHORITY = (MANDATE_ID, ROLE, TOOL, CHAIN_ID, str(CAP_WEI))


class Ledger:
    def __init__(self, root, lock_timeout=LOCK_TIMEOUT):
        self.path = Path(root).resolve() / '.kit' / DB_NAME
        self.lock_timeout = lock_timeout

    def connect(self):
        self.path.parent.mkdir(exist_ok=True)
        con = sqlite3.connect(self.path, timeout=self.lock_timeout, isolation_level=None)
        try:
            con.execute('pragma synchronous = full')
            con.executescript(SCHEMA)
        except BaseException:
            con.close()
            raise
        return con

    def _admit(self, con, t, address):
        """One exclusive transaction: authority check, budget admission, durable preimage. Commits or raises."""
        con.execute('begin immediate')
        try:
            row = con.execute('select mandate, role, tool, chain_id, cap_wei from authority').fetchone()
            if row is None:
                con.execute('insert into authority values (1, ?, ?, ?, ?, ?, ?)', AUTHORITY + (time.time(),))
            elif tuple(row) != AUTHORITY:
                raise GuardRejected('persisted authority does not match this runtime')
            used = con.execute('select status from intents').fetchone()
            if used:
                raise GuardRejected(f'the one lifetime intent is already consumed ({used[0]}); no new signature')
            if t.total_wei > CAP_WEI:
                raise GuardRejected('above the lifetime cap')
            con.execute('insert into intents values (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, null, ?, null)',
                        (MANDATE_ID, address, t.chain_id, str(t.nonce), t.to.lower(), str(t.value), str(t.gas),
                         t.fee_kind, str(t.max_fee), str(t.priority_fee), '0x' + t.data.hex(), str(t.total_wei),
                         t.preimage(), t.preimage_sha256(), 'presign', time.time()))
            con.execute('commit')
        except BaseException:
            if con.in_transaction:
                con.execute('rollback')
            raise

    def _record_signed(self, con, signed_hash):
        con.execute('begin immediate')
        try:
            n = con.execute("update intents set status = 'signed', signed_hash = ?, signed_at = ? "
                            "where id = 1 and status = 'presign'", (signed_hash, time.time())).rowcount
            if n != 1:
                raise sqlite3.IntegrityError('intent not in presign state')
            con.execute('commit')
        except BaseException:
            if con.in_transaction:
                con.execute('rollback')
            raise

    def sign(self, account, tx, expect=None):
        """Validate, admit and persist, sign once, persist the signed hash, then return the signed transaction.
        expect: (to, wei, data bytes) of the kit.pay request this signature serves."""
        t = normalize(tx)
        if expect is not None:
            to, wei, data = expect
            if not isinstance(to, str) or to.lower() != t.to.lower() or type(wei) is not int or wei != t.value \
                    or bytes(data) != t.data:
                raise GuardRejected('transaction does not match the kit.pay request')
        try:
            con = self.connect()
        except sqlite3.Error:
            raise GuardUnavailable('gas guard ledger unavailable; nothing signed') from None
        try:
            try:
                self._admit(con, t, account.address)
            except sqlite3.Error:
                raise GuardUnavailable('gas guard could not persist the intent; nothing signed') from None
            # From here the intent is consumed forever: any failure below leaves it unusable (no retry).
            signed = account.sign_transaction(t.to_sign())
            raw = bytes(signed.raw_transaction)
            signed_hash = '0x' + keccak(raw).hex()
            if bytes(signed.hash) != keccak(raw) or Account.recover_transaction(raw) != account.address:
                raise GuardUnavailable('signed transaction does not match the signer; do not broadcast')
            try:
                self._record_signed(con, signed_hash)
            except Exception:
                raise GuardUnavailable('signed hash not persisted; do not broadcast') from None
            return signed
        finally:
            con.close()
