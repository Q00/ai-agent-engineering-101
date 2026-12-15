"""Parent-only client: fixed POST /api/owned-decision/prices with NO body and NO query on loopback.
The app key is read from ROOT/.kit/app.key and sent only as the miniapp_access cookie; it is never printed.
Prints the safe summary only (status, nonce, proposal file + sha256). Run ONLY after the parent restart approval:
  <round-4>/.venv/Scripts/python.exe -I READONLY_PRICES_OPUS_20261201/prices_client.py"""
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
APP_KEY = ROOT / '.kit' / 'app.key'
SAFE = ('ok', 'status', 'error', 'reason', 'error_class', 'nonce', 'proposal_file', 'proposal_sha256', 'units',
        'ttl_expires_at', 'raw_reply_sha256')


def main():
    port = int(os.environ.get('OWNED_DECISION_APP_PORT', '18840'))
    key = APP_KEY.read_text(encoding='utf-8').strip()
    req = urllib.request.Request(f'http://127.0.0.1:{port}/api/owned-decision/prices', data=b'', method='POST',
                                 headers={'host': f'127.0.0.1:{port}', 'x-owner-decision': '1',
                                          'cookie': 'miniapp_access=' + key, 'content-length': '0'})
    try:
        with urllib.request.urlopen(req, timeout=240) as r:
            code, out = r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        code, out = e.code, json.loads(e.read() or b'{}')
    print(json.dumps({'http': code, **{k: out.get(k) for k in SAFE if k in out}}, ensure_ascii=False))
    return 0 if code == 200 else 1


if __name__ == '__main__':
    sys.exit(main())
