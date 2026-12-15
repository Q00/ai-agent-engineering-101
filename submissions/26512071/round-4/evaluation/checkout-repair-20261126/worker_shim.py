"""Runs the official forge_runner.main unchanged (same permission guard, Kit, signer client) with one test-only
substitution: httpx.get serves a fixture inventory file, so no market network is touched.
argv: <scripts/round4 dir> <tool dir> call|test <inventory json>"""
import json, sys
scripts, tool, mode, inv_path = sys.argv[1:5]
sys.path.insert(0, scripts)
import httpx, forge_runner
with open(inv_path, encoding='utf-8') as f:
    INV = json.load(f)


class R:
    status_code = 200

    def __init__(s, body):
        s.body = body

    def json(s):
        return json.loads(json.dumps(s.body))


def fake_get(url, **kw):
    if url.endswith('/api/inventory'):
        return R(INV)
    if url.endswith('/api/catalog'):
        return R({'items': [{'sku': u['sku'], 'name': u['name'], 'list_price': u['list_price']} for u in INV['units']]})
    raise PermissionError('fixture: no other market HTTP')


httpx.get = fake_get
sys.argv = [forge_runner.__file__, tool, mode]
forge_runner.main()
