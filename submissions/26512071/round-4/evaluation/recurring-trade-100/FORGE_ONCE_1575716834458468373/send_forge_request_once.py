"""PARENT-ONLY: send FORGE_REQUEST.txt to the existing live Mind exactly ONCE via operator_client.request (same
authenticated local mini-app transport; access key read in memory, never printed). NO retry, ever:
logs/FORGE_REQUEST_SENT.json is created O_EXCL BEFORE the network call and its presence refuses any re-run.
A timeout/network error is recorded as OUTCOME_UNKNOWN (the Mind may still act) and is never resent.
Preconditions: latest replace/readback receipt ok; gate marker pid == live generation pid; live gate OPEN; no run pin."""
import hashlib
import json
import os
import sys
import time
from pathlib import Path

TASK = Path(__file__).resolve().parent
ROOT = TASK.parents[2]
LOGS = TASK / 'logs'
REQ = TASK / 'FORGE_REQUEST.txt'
sys.path[:0] = [str(TASK), str(ROOT / 'evaluation/sales-readiness')]
import forge_gate  # noqa: E402


def excl(path, obj):
    fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        os.write(fd, json.dumps(obj, indent=1, ensure_ascii=False, default=str).encode('utf-8'))
        os.fsync(fd)
    finally:
        os.close(fd)


def preconditions():
    stop = []
    rb = sorted(list(LOGS.glob('replace-*.json')) + list(LOGS.glob('readback-*.json')), key=lambda p: p.stat().st_mtime)
    last = json.loads(rb[-1].read_text(encoding='utf-8')) if rb else None
    last = (last or {}).get('readback', last) if last and last.get('mode') == 'replace' else last
    if not last or not last.get('ok'):
        stop.append('no_ok_readback')
    gen = json.loads((ROOT / 'evaluation/forum-engagement-claude/generation.json').read_text(encoding='utf-8'))
    m = LOGS / 'gate_marker.json'
    marker = json.loads(m.read_text(encoding='utf-8')) if m.exists() else {}
    if marker.get('pid') != gen.get('pid') or marker.get('marker') != forge_gate.MARKER or marker.get('gate_config_kind') != 'live':
        stop.append('gate_marker_not_live_generation')
    st = forge_gate.Gate(forge_gate.LIVE).status()
    if st['state'] != 'OPEN' or st['run_accepted']:
        stop.append('live_gate_not_open:' + st['state'])
    return stop, {'generation_pid': gen.get('pid'), 'marker_pid': marker.get('pid'), 'gate': st}


def main():
    text = REQ.read_text(encoding='utf-8')
    sha = hashlib.sha256(text.encode('utf-8')).hexdigest()
    if len(text) > 1500:
        sys.exit('refused: request longer than operator_client limit 1500')
    if (LOGS / 'FORGE_REQUEST_SENT.json').exists():
        sys.exit('refused: the single forge request was already sent; never resend')
    stop, ctx = preconditions()
    if stop:
        print(json.dumps({'refused': stop, 'ctx': ctx}, indent=1))
        return 2
    excl(LOGS / 'FORGE_REQUEST_SENT.json', {'at': time.time(), 'request_sha256': sha, 'chars': len(text), 'ctx': ctx,
                                            'transport': 'operator_client.request POST /api/chat user=operator', 'retry': 'NEVER'})
    import operator_client
    try:
        out = operator_client.request('/api/chat', {'user': 'operator', 'text': text}, timeout=600)
        excl(LOGS / 'FORGE_REQUEST_RESPONSE.json', {'at': time.time(), 'request_sha256': sha, 'response': out})
        print(json.dumps({'sent': True, 'request_sha256': sha, 'response_file': 'logs/FORGE_REQUEST_RESPONSE.json'}))
        return 0
    except BaseException as e:      # noqa: B902  unknown outcome: never resend
        excl(LOGS / 'FORGE_REQUEST_OUTCOME_UNKNOWN.json', {'at': time.time(), 'request_sha256': sha,
                                                          'error_type': type(e).__name__, 'resend': 'FORBIDDEN'})
        print(json.dumps({'sent': 'UNKNOWN', 'error_type': type(e).__name__}))
        return 5


if __name__ == '__main__':
    sys.exit(main())
