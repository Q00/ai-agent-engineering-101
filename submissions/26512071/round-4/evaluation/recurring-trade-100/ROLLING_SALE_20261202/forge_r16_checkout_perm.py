"""ROLLING_SALE round 16 (owner chat 2026-12-03 "진행해" to the r16 request). Root cause of every non-Kleenex/돼지갈비
checkout_failed (청소포 x2, 명란): tools/generic_sku_checkout/permission.yml (v9) write-allowlists only
demand_checkout_records/{Ge7c7a1f6,Gee21123c,Gfb75cab6}.json(+.tmp/.lock); the frozen v9 checkout writes
demand_checkout_records/<sku>.json.tmp for any other registered SKU -> forge_runner guarded_open PermissionError ->
caught -> 'checkout_failed' (journal untouched; reproduced in isolation: same code reaches sign once writable).
Fix = an OFFICIAL kit forge of generic_sku_checkout v10 through agent_kit.Toolbox.forge (the forge_tool code path: the
tool's own test runs in the sandbox, v9 moves to tools/.deprecated/generic_sku_checkout@9, the kit writes forge.json).
logic.py and test.py are byte-identical to v9 (registry logic_sha256 unchanged); only permission.write gains the
directory 'demand_checkout_records'. Nothing else (network/identity/wallet/pay_limit/timeout) changes.
usage: forge_r16_checkout_perm.py ROOT [--apply]   (without --apply: refuses unless ROOT is not the live root)"""
import hashlib, json, shutil, sys, time
from pathlib import Path

KIT = Path('C:/Users/qkrgk/Projects/agent-course-round4/scripts/round4')
LIVE = Path('C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4')
HERE = Path(__file__).resolve().parent
NAME = 'generic_sku_checkout'
PRE = {'permission.yml': '3efffaff74b058a6e2cf7919669eaf826087b112f68ad4238ef74a09ed5c4cbc',
       'logic.py': '3f20f986172550245477499b1b270117efb6103c1b2cacfa86781d6d301d8579',
       'test.py': 'dbb4cb6d1727d8e52db80c43cb45c4b8bbd643b6b0478d4227131c01af990e91'}
ADD = 'demand_checkout_records'
sys.path.insert(0, str(KIT))
import agent_kit as ak            # noqa: E402
import forge_runner as fr         # noqa: E402


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class NoSigner:                    # the tool's test never signs (kit.testing -> rejected); no capability is granted
    url = None

    def grant(self, *a):
        return None

    def revoke(self, cap):
        return []


def main(root, apply):
    root = Path(root).resolve()
    if (root == LIVE.resolve()) != apply:
        raise SystemExit('live root needs --apply; --apply only on the live root')
    d = root / 'tools' / NAME
    got = {f: sha(d / f) for f in PRE}
    if got != PRE or json.loads((d / 'forge.json').read_text(encoding='utf-8')).get('version') != 9:
        raise SystemExit('preimage mismatch: %s' % got)
    if (root / 'tools' / '.deprecated' / (NAME + '@9')).exists():
        raise SystemExit('deprecated @9 slot already exists; refusing (kit would replace it)')
    keep = HERE / ('preserved_r15' if apply else 'preserved_r15_rehearsal') / NAME
    keep.mkdir(parents=True, exist_ok=True)
    for f in ('permission.yml', 'logic.py', 'test.py', 'forge.json'):
        shutil.copyfile(d / f, keep / f)
    meta = fr.parse_permission((d / 'permission.yml').read_text(encoding='utf-8'))
    perm = dict(meta['permission'])
    if ADD in perm['write']:
        raise SystemExit('already present')
    perm['write'] = list(perm['write']) + [ADD]
    ctx = {'market': 'https://market.ourolabs.ai', 'name': 'kimchyoungman', 'tokens': {}, 'addresses': {},
           'signer': NoSigner(), 'shop_url': None}
    tb = ak.Toolbox(root, ctx)
    assert tb.tools[NAME]['version'] == 9, tb.tools.get(NAME)
    res = tb.forge({'name': NAME, 'description': meta['description'], 'permission': perm,
                    'logic': (d / 'logic.py').read_text(encoding='utf-8'),
                    'test': (d / 'test.py').read_text(encoding='utf-8')})
    post = {f: sha(d / f) for f in PRE}
    rec = {'at': time.time(), 'root': str(root), 'forge': res, 'pre': got, 'post': post,
           'forge_json': json.loads((d / 'forge.json').read_text(encoding='utf-8')),
           'logic_unchanged': post['logic.py'] == PRE['logic.py'], 'test_unchanged': post['test.py'] == PRE['test.py'],
           'deprecated_v9_kept': all((root / 'tools/.deprecated' / (NAME + '@9') / f).exists() for f in PRE),
           'reload_ok': NAME in ak.Toolbox(root, ctx).tools}
    (HERE / ('FORGE_R16_RECEIPT.json' if apply else 'FORGE_R16_REHEARSAL.json')).write_text(
        json.dumps(rec, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(rec, indent=1, ensure_ascii=False))
    return 0 if res.get('test') == 'passed' and rec['logic_unchanged'] and rec['reload_ok'] else 3


if __name__ == '__main__':
    sys.exit(main(sys.argv[1], '--apply' in sys.argv[2:]))
