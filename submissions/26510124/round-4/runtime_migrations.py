"""Narrow, reversible cleanup of a proven synthetic refund, never real payments."""
import hashlib
import json
import os
from pathlib import Path

# The exact record created by shop_refund/test.py in the 2026-11-25 snapshot.
# A zero hash alone is NOT enough evidence to discard a financial record.
TEST_REFUND_SHA256 = 'ae1c87acaeae4a44f20c40a2e61ea8a72623f23a9b0bcf84f053cc119c444e46'


def quarantine_test_refund(root):
    root = Path(root)
    path = root / 'state/shop/refunds.json'
    if not path.exists(): return False
    original = path.read_bytes()
    try:
        records = json.loads(original)
        record = records.get('t')
        digest = hashlib.sha256(json.dumps(record, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        if digest != TEST_REFUND_SHA256: return False
    except (ValueError, AttributeError, TypeError):
        return False
    saved = root / '.local/quarantine' / hashlib.sha256(original).hexdigest()
    saved.mkdir(parents=True, exist_ok=True, mode=0o700)
    backup = saved / 'refunds-original.json'
    if not backup.exists():
        with backup.open('xb') as stream:
            os.chmod(backup, 0o600)
            stream.write(original); stream.flush(); os.fsync(stream.fileno())
    if backup.read_bytes() != original:
        raise ValueError('Quarantine backup mismatch; original refund state left unchanged')
    # Called before role threads start; preserve other records and exact backup.
    if path.read_bytes() != original:
        raise ValueError('Refund state changed during quarantine; no replacement made')
    del records['t']
    temp = path.with_suffix('.quarantine-tmp')
    with temp.open('w') as stream:
        os.chmod(temp, 0o600)
        json.dump(records, stream, ensure_ascii=False, indent=2)
        stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
    temp.replace(path)
    (saved / 'reason.json').write_text(json.dumps({
        'reason': 'Exact known synthetic refund test record; not a confirmed chain payment',
        'removed_key': 't', 'record_sha256': digest,
        'original_sha256': hashlib.sha256(original).hexdigest(),
        'evidence': 'inspection-20261125T011805Z-e6758917, shop_refund/test.py'}, indent=2) + '\n')
    return True
