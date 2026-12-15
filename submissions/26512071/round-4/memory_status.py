"""Read-only operational-memory status: counts and fault codes only, no customer text."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ops_memory


def status(root):
    root = Path(root)
    if not (root/'memory'/ops_memory.DB_NAME).exists():
        return {'state': 'absent', 'schema': ops_memory.SCHEMA}
    memory = ops_memory.OpsMemory(root, read_only=True)
    out = {'state': 'fault' if memory.fault else 'ok', 'schema': ops_memory.SCHEMA, 'fault': memory.fault}
    if memory.fault:
        return out
    try:
        rows = memory.rows()
    except ops_memory.MemoryFault as exc:
        return dict(out, state='fault', fault=str(exc))
    replies = {r['payload'].get('answers') for r in rows if r['kind'] in ('reply', 'handler_outcome')}
    out.update(rows=len(rows), kinds=dict(Counter(r['kind'] for r in rows)),
               unanswered_messages=sum(r['kind'] in ops_memory.CUSTOMER_KINDS and r['id'] not in replies for r in rows),
               scopes=len({r['scope'] for r in rows if r['scope']}),
               last_observed_at=int(max((r['observed_at'] for r in rows), default=0)),
               future_events=sum(bool(r['payload'].get('event_time_in_future')) for r in rows),
               verified_settlements=0, settlement_verifier='none', checked_at=int(time.time()))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', default=str(Path(__file__).resolve().parent))
    print(json.dumps(status(parser.parse_args().root), sort_keys=True))


if __name__ == '__main__':
    main()
