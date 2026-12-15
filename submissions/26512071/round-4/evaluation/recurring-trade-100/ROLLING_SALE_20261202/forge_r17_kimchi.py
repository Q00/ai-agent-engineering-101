"""ROLLING_SALE round 17 (owner chat 2026-12-03 "김치도 고쳐줘"). Every 총각김치 (G02f9f99c) checkout failed:
the archived generic v6 source run by the generic_sku_checkout wrapper has
    if ... or sku=='G02f9f99c':return fail('invalid_sku')
(kimchi once had its own kimchi_checkout tool + kimchi_checkout_state_v1.json; the customer route today is only the
sale runtime -> generic_sku_checkout, the agent mind is maintenance-closed). Customers saw invalid_sku (forum 김성복,
박혁진, 안요한) and the B unit got held_unit_outside_release while the C unit stayed claimed.
Fix:
 1. OFFICIAL kit forge generic_sku_checkout v11 (agent_kit.Toolbox.forge): the wrapper applies ONE more exact patch to
    the hash-checked v6 source - remove " or sku=='G02f9f99c'" (count must be exactly 1, else source_mismatch). Nothing
    else in the wrapper, v6 source, frozen v9 source, test.py or permission (v10's) changes.
 2. Registry migration in the same lock: every PARENT_ACTIVATION checkout_registry entry whose logic_sha256 == the v10
    wrapper hash is moved to the v11 hash (v6 run() and rolling.documents both require entry hash == the live wrapper).
    CAS on bytes; old bytes kept in round4_rolling_sale_v1/registry_history like renew.py does.
usage: forge_r17_kimchi.py ROOT [--apply] [--registry-history DIR]"""
import hashlib, json, os, shutil, sys, time
from pathlib import Path

KIT = Path('C:/Users/qkrgk/Projects/agent-course-round4/scripts/round4')
LIVE = Path('C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4')
WIN = Path('C:/Users/qkrgk/AppData/Local/hermes/operational-approvals/round4_rolling_sale_v1')
HERE = Path(__file__).resolve().parent
NAME = 'generic_sku_checkout'
REGISTRY = 'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'
V6 = 'tools/.deprecated/generic_sku_checkout@6/logic.py'
PRE = {'permission.yml': '58e9dc82a099b19cd488c2527692ef8bf60d099d594301990295f1dec9d9a3f7',
       'logic.py': '3f20f986172550245477499b1b270117efb6103c1b2cacfa86781d6d301d8579',
       'test.py': 'dbb4cb6d1727d8e52db80c43cb45c4b8bbd643b6b0478d4227131c01af990e91'}
ANCHOR = "        s = s.replace(OLD, repr(RH), 1)\n"
INSERT = ("        KX = \" or sku=='G02f9f99c'\"     # r17: kimchi is sold through this wrapper too (owner chat)\n"
          "        if s.count(KX) != 1:\n"
          "            return {'status': 'rejected', 'reason': 'source_mismatch'}\n"
          "        s = s.replace(KX, '', 1)\n")
sys.path.insert(0, str(KIT))
import agent_kit as ak            # noqa: E402
import forge_runner as fr         # noqa: E402


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class NoSigner:
    url = None

    def grant(self, *a):
        return None

    def revoke(self, cap):
        return []


def new_logic(old):
    nl = '\r\n' if '\r\n' in old else '\n'
    anchor, insert = ANCHOR.replace('\n', nl), INSERT.replace('\n', nl)
    if old.count(anchor) != 1:
        raise SystemExit('anchor not found exactly once')
    return old.replace(anchor, anchor + insert, 1)


def main(root, apply, hist):
    root = Path(root).resolve()
    if (root == LIVE.resolve()) != apply:
        raise SystemExit('live root needs --apply; --apply only on the live root')
    d = root / 'tools' / NAME
    got = {f: sha(d / f) for f in PRE}
    if got != PRE or json.loads((d / 'forge.json').read_text(encoding='utf-8')).get('version') != 10:
        raise SystemExit('preimage mismatch: %s' % got)
    if (root / 'tools/.deprecated' / (NAME + '@10')).exists():
        raise SystemExit('deprecated @10 slot exists')
    v6 = (root / V6).read_text(encoding='utf-8')
    if v6.count(" or sku=='G02f9f99c'") != 1:
        raise SystemExit('v6 kimchi guard not found exactly once')
    regp = root / REGISTRY
    reg_old = regp.read_bytes()
    reg = json.loads(reg_old)
    stale = [k for k, e in reg['checkout_registry'].items() if e.get('logic_sha256') != PRE['logic.py']]
    if stale:
        raise SystemExit('registry entries not on the v10 wrapper hash: %s' % stale)
    keep = HERE / ('preserved_r16' if apply else 'preserved_r16_rehearsal') / NAME
    keep.mkdir(parents=True, exist_ok=True)
    for f in ('permission.yml', 'logic.py', 'test.py', 'forge.json'):
        shutil.copyfile(d / f, keep / f)
    shutil.copyfile(regp, keep.parent / 'PARENT_ACTIVATION.json')
    logic_src = (d / 'logic.py').read_bytes().decode('utf-8')
    logic_new = new_logic(logic_src)
    meta = fr.parse_permission((d / 'permission.yml').read_text(encoding='utf-8'))
    ctx = {'market': 'https://market.ourolabs.ai', 'name': 'kimchyoungman', 'tokens': {}, 'addresses': {},
           'signer': NoSigner(), 'shop_url': None}
    tb = ak.Toolbox(root, ctx)
    assert tb.tools[NAME]['version'] == 10
    res = tb.forge({'name': NAME, 'description': meta['description'], 'permission': dict(meta['permission']),
                    'logic': logic_new, 'test': (d / 'test.py').read_text(encoding='utf-8')})
    if res.get('test') != 'passed':
        print(json.dumps(res, ensure_ascii=False)); return 3
    new_hash = sha(d / 'logic.py')
    for e in reg['checkout_registry'].values():
        e['logic_sha256'] = new_hash
    if regp.read_bytes() != reg_old:
        raise SystemExit('registry_cas_conflict (forge done; registry untouched - rerun migration)')
    hist.mkdir(parents=True, exist_ok=True)
    (hist / ('PARENT_ACTIVATION.%d.json' % int(time.time()))).write_bytes(reg_old)
    tmp = Path(str(regp) + '.r17.tmp')
    tmp.write_bytes(json.dumps(reg, ensure_ascii=False, indent=1).encode('utf-8'))
    os.replace(tmp, regp)
    post = {f: sha(d / f) for f in PRE}
    rec = {'at': time.time(), 'root': str(root), 'forge': res, 'pre': got, 'post': post,
           'forge_json': json.loads((d / 'forge.json').read_text(encoding='utf-8')),
           'permission_unchanged': post['permission.yml'] != '' and fr.parse_permission(
               (d / 'permission.yml').read_text(encoding='utf-8'))['permission'] == meta['permission'],
           'test_unchanged': post['test.py'] == PRE['test.py'],
           'logic_diff_lines': [l for l in logic_new.splitlines() if l not in logic_src.splitlines()],
           'registry_entries_migrated': sorted(reg['checkout_registry']),
           'deprecated_v10_kept': all((root / 'tools/.deprecated' / (NAME + '@10') / f).exists() for f in PRE),
           'reload_ok': NAME in ak.Toolbox(root, ctx).tools}
    (HERE / ('FORGE_R17_RECEIPT.json' if apply else 'FORGE_R17_REHEARSAL.json')).write_text(
        json.dumps(rec, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(rec, indent=1, ensure_ascii=False))
    return 0 if rec['reload_ok'] and rec['permission_unchanged'] and rec['test_unchanged'] else 3


if __name__ == '__main__':
    a = sys.argv[1:]
    h = Path(a[a.index('--registry-history') + 1]) if '--registry-history' in a else WIN / 'registry_history'
    sys.exit(main(a[0], '--apply' in a, h))
