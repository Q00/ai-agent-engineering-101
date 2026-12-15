"""Task-local immutable gas diagnostic receipts (GAS_PREFLIGHT_BRIEF) — OUTSIDE every financial ledger.

Future failures only: a preflight rejection before admission, or a GuardRejected at the BatchLedger before-sign
boundary. Never a retroactive recovery of the original failure; never marks any ledger row failed/resolved/released.
Allowlisted fields only (no exception text, keys, JWT, accounts, signed raw, remote text). Exclusive create + sha256
sidecar; any persistence problem raises ReceiptError so callers fail closed.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import time

HERE = Path(__file__).resolve().parent
RECEIPT_ROOT = HERE / 'GAS_PREFLIGHT_RECEIPTS'
SCHEMA = 'gas-diagnostic-receipt-v1'
STAGES = frozenset({'preflight_before_admission', 'before_sign'})
REASON_CODES = frozenset({
    'gas_bound_above_max_gas_wei', 'total_above_cap', 'rpc_unavailable', 'rpc_malformed', 'pay_algorithm_drift',
    'shop_address_unavailable', 'shop_address_noncanonical', 'quote_pay_malformed',
    'normalize_rejected', 'no_kit_pay_request', 'kit_pay_request_mismatch', 'admitted_unit_count',
    'admitted_quote_mismatch', 'reserved_exceeded', 'intent_integrity'})
INT_FIELDS = ('gas', 'max_fee', 'value', 'estimate', 'fee_bound', 'max_gas_wei', 'reserved_wei', 'total_wei')
SHA_FIELDS = ('native_source_sha256', 'sdk_pay_sha256', 'owned_code_sha256')
ALLOWED = frozenset({'schema', 'stage', 'reason_code', 'quote_id', 'created', *INT_FIELDS, *SHA_FIELDS})
_QID = re.compile(r'[A-Za-z0-9_-]{1,64}')
_SHA = re.compile(r'[0-9a-f]{64}')


class ReceiptError(Exception):
    pass


def clean_qid(v):
    return v if isinstance(v, str) and _QID.fullmatch(v) else None


def _check(r):
    if set(r) - ALLOWED or r.get('schema') != SCHEMA or r.get('stage') not in STAGES \
            or r.get('reason_code') not in REASON_CODES:
        raise ReceiptError('receipt_not_allowlisted')
    if r.get('quote_id') is not None and clean_qid(r['quote_id']) is None:
        raise ReceiptError('receipt_not_allowlisted')
    for k in INT_FIELDS:
        if k in r and r[k] is not None and not (type(r[k]) is int and r[k] >= 0):
            raise ReceiptError('receipt_not_allowlisted')
    for k in SHA_FIELDS:
        if k in r and r[k] is not None and not (isinstance(r[k], str) and _SHA.fullmatch(r[k])):
            raise ReceiptError('receipt_not_allowlisted')
    if type(r.get('created')) is not int:
        raise ReceiptError('receipt_not_allowlisted')


def write(stage, reason_code, root=None, clock=time.time, **fields):
    """Exclusive-create <stage>-<digest16>.json + .sha256 under the fixed task-local subtree. Returns (path, sha)."""
    r = dict(schema=SCHEMA, stage=stage, reason_code=reason_code, created=int(clock()), **fields)
    _check(r)
    base = Path(root or RECEIPT_ROOT).resolve()
    if not (base == RECEIPT_ROOT or base.is_relative_to(HERE)) or base == HERE:
        raise ReceiptError('receipt_root_outside_task')
    body = json.dumps(r, sort_keys=True, separators=(',', ':')).encode()
    digest = hashlib.sha256(body).hexdigest()
    p = base / f'{stage}-{digest[:16]}.json'
    # Repeating an identical rejection is idempotent only when BOTH immutable files match.
    # Never repair a partial/tampered pair automatically.
    def same_pair():
        try:
            return p.read_bytes() == body and p.with_suffix('.json.sha256').read_bytes() == digest.encode()
        except OSError:
            return False
    if p.exists():
        if same_pair():
            return p, digest
        raise ReceiptError('receipt_existing_pair_mismatch')
    try:
        base.mkdir(parents=True, exist_ok=True)
        for path, data in ((p, body), (p.with_suffix('.json.sha256'), digest.encode())):
            with open(path, 'xb') as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.chmod(path, 0o444)
    except OSError:
        raise ReceiptError('receipt_unpersisted') from None
    return p, digest


def verify(path):
    """True only if the body still matches its sidecar digest and the allowlist."""
    p = Path(path)
    try:
        body, want = p.read_bytes(), p.with_suffix('.json.sha256').read_text()
        if hashlib.sha256(body).hexdigest() != want:
            return False
        _check(json.loads(body))
        return True
    except (OSError, ValueError, ReceiptError):
        return False
