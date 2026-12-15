"""TEST REFERENCE ONLY. Not a market tool, journal, receipt verifier or deployed memory.
Fixture events express expected semantics; callers supply already-verified evidence.
Single-process acceptance oracle; no concurrency or financial recovery guarantees.
"""
import json
from pathlib import Path

STATES = {'QUOTED', 'AGREED', 'PAYMENT_PENDING', 'SETTLED', 'REFUSED', 'UNKNOWN'}
KEYS = ('shop', 'order', 'sku', 'unit', 'checkout_hash', 'conditions')

class Memory:
    def __init__(self, path):
        self.path = Path(path)
        self.rows = json.loads(self.path.read_text(encoding='utf-8')) if self.path.exists() else []
        if not isinstance(self.rows, list):
            raise ValueError('corrupt fixture state')
        refs = set()
        for row in self.rows:
            self.validate(row)
            if row['source_ref'] in refs:
                raise ValueError('duplicate source in fixture state')
            refs.add(row['source_ref'])

    @staticmethod
    def validate(event):
        required = set(KEYS) | {'source_ref', 'event_time', 'observed_time', 'status', 'reason', 'amount'}
        if not isinstance(event, dict) or not required <= event.keys():
            raise ValueError('incomplete fixture event')
        if event['status'] not in STATES or not isinstance(event['conditions'], dict):
            raise ValueError('invalid fixture status/conditions')
        for k in ('shop', 'order', 'sku', 'unit', 'checkout_hash', 'source_ref'):
            if not isinstance(event[k], str) or not event[k]:
                raise ValueError('missing exact fixture identifier')
        for k in ('event_time', 'observed_time', 'amount'):
            if type(event[k]) is not int or event[k] < 0:
                raise ValueError('invalid fixture numeric value')

    def ingest(self, event):
        self.validate(event)
        for row in self.rows:
            if row['source_ref'] == event['source_ref']:
                if row != event:
                    raise ValueError('conflicting immutable source_ref')
                return False
        self.rows.append(event.copy())
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(self.rows, sort_keys=True), encoding='utf-8')
        tmp.replace(self.path)
        return True

    def read(self, binding, as_of):
        rows = [r for r in self.rows if all(r[k] == binding[k] for k in KEYS)
                and max(r['event_time'], r['observed_time']) <= as_of]
        latest = max(rows, key=lambda r: (r['event_time'], r['observed_time']), default=None)
        return {'status': latest['status'] if latest else 'UNKNOWN',
                'paid_count': len({(r['shop'], r['order'], r['checkout_hash']) for r in rows if r['status'] == 'SETTLED'}),
                'source_refs': [r['source_ref'] for r in rows]}
