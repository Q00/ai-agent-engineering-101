"""Owned sandbox child: runs the frozen market-authored adaptive_price_refresh@4 source unchanged, once, in its own
process and temp workspace. Request JSON on stdin; one result JSON on stdout. Transport only, no price logic.

stdin: {source, source_sha256, workdir, kit_dir, market, inventory (served snapshot or null), args}
- source bytes must hash to source_sha256 before anything is compiled (wrong hash -> zero execution).
- all sockets are denied; the native `httpx` import resolves to a private stub that answers exactly
  GET {market}/api/inventory with the already collected snapshot and refuses everything else.
- kit is the official forge_runner.Kit, testing=False, no signer/wallet; the shop token is a placeholder, not a credential.
- native writes (adaptive_price_policy.json + lock/tmp) land only in workdir."""
import hashlib
import json
import os
import socket
import sys
import types

PLACEHOLDER_TOKEN = 'snapshot-sandbox-no-credential'


def _deny(*a, **k):
    raise PermissionError('network denied in snapshot sandbox')


def main():
    req = json.loads(sys.stdin.read())
    with open(req['source'], 'rb') as f:
        src = f.read()
    if hashlib.sha256(src).hexdigest() != req['source_sha256']:
        print(json.dumps({'state': 'source_hash_mismatch'}))
        return 3
    sys.path.insert(0, req['kit_dir'])
    import forge_runner                                  # official Kit; imported before the network is cut
    for name in ('connect', 'connect_ex', 'sendto'):
        setattr(socket.socket, name, _deny)
    socket.create_connection = socket.getaddrinfo = _deny

    market, inventory, calls = req['market'], req['inventory'], []

    class Response:
        def __init__(self, body):
            self.status_code, self._body = 200, body

        def raise_for_status(self):
            return None

        def json(self):
            return json.loads(json.dumps(self._body))

    def get(url, headers=None, timeout=None, **kw):
        calls.append(url)
        if url == market + '/api/inventory' and inventory is not None \
                and (headers or {}).get('authorization') == 'Bearer ' + PLACEHOLDER_TOKEN:
            return Response(inventory)
        raise PermissionError('snapshot sandbox serves only the collected inventory snapshot')

    stub = types.ModuleType('httpx')
    stub.get = get
    for name in ('post', 'put', 'patch', 'delete', 'request', 'stream', 'Client', 'AsyncClient'):
        setattr(stub, name, _deny)
    sys.modules['httpx'] = stub

    os.chdir(req['workdir'])
    path = os.path.join(req['workdir'], 'logic.py')
    with open(path, 'wb') as f:
        f.write(src)
    kit = forge_runner.Kit({'market': market, 'name': 'snapshot-sandbox', 'entities': ['shop'],
                            'tokens': {'shop': PLACEHOLDER_TOKEN}}, {}, False)
    ns = {'__name__': 'frozen_adaptive_price_refresh_v4', '__file__': path}
    exec(compile(src, path, 'exec'), ns)
    try:
        out, error = ns['run'](req['args'], kit), None
    except Exception as e:                               # native crash is reported, never repaired
        out, error = None, '%s: %s' % (type(e).__name__, e)
    try:
        with open(os.path.join(req['workdir'], 'adaptive_price_policy.json'), encoding='utf-8') as f:
            cache = f.read()
    except OSError:
        cache = None
    print(json.dumps({'state': 'ran', 'native_output': out, 'native_error': error, 'native_cache': cache,
                      'network_calls': calls}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
