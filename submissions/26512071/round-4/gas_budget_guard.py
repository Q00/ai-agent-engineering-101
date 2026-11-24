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
