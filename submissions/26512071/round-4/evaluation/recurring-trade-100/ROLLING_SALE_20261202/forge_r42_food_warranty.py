"""ROLLING_SALE round 42 (owner chat 2026-12-07 "보증 없음 해결하라고 했지"). Customer feedback 공만기-1740 (18:3x):
food checkout said "보증 없음", buyer did not pay. Owner: fix it. Change: food checkouts get the same honest 6 h warranty
as goods. Refunds stay manual (each breakage/claim is reported to the owner, who approves each refund).
Forge part: OFFICIAL kit forge generic_sku_checkout v14. The wrapper's r24 patch tuple changes from
    'warranty_hours':(6 if CONFIG_KIND=='goods' else 0),   ->   'warranty_hours':6,
(exactly once, else abort). Nothing else in the wrapper, v6, v9, test.py or permission changes. Registry migrated
v13 -> v14 in the same lock (as r17/r24/r25). The sale guard (sale_native warranty_for) and sale_service texts move in
the SAME transition: patch_r42_food_warranty.py.
usage: forge_r42_food_warranty.py ROOT [--apply] [--registry-history DIR]"""
import hashlib, json, os, shutil, sys, time
from pathlib import Path

KIT = Path('C:/Users/qkrgk/Projects/agent-course-round4/scripts/round4')
LIVE = Path('C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4')
WIN = Path('C:/Users/qkrgk/AppData/Local/hermes/operational-approvals/round4_rolling_sale_v1')
HERE = Path(__file__).resolve().parent
NAME = 'generic_sku_checkout'
REGISTRY = 'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'
V6 = 'tools/.deprecated/generic_sku_checkout@6/logic.py'
PRE = {'permission.yml': '450926d24c7d88a5b9a345a5c8442b08b3d70faedec96f781c2dad979d9357a8',
       'logic.py': 'bfa8db6f3c7fc77b730b3eb18646b766eb21ba122754a3794319bf95a5a5f234',
       'test.py': 'dbb4cb6d1727d8e52db80c43cb45c4b8bbd643b6b0478d4227131c01af990e91'}
ANCHOR = "        s = s.replace(NX, \"  ns={'CONFIG_KIND':kind,'CONFIG_SKU':sku,\", 1)\n"
INSERT = r'''        LX = '  price=P(args,kit,sku,path,legacy)'     # r25: past-buyer price, lower only (owner chat "3% for past buyers")
        if s.count(LX) != 1:
            return {'status': 'rejected', 'reason': 'source_mismatch'}
        s = s.replace(LX, LX + "\n  lp=args['data'].get('loyalty_price')\n  if lp is not None:\n   if type(lp) is not int or price is None or not 0<lp<=price:return fail('loyalty_price_invalid')\n   price=lp", 1)
'''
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


OLDW = "'warranty_hours':(6 if CONFIG_KIND=='goods' else 0),"
NEWW = "'warranty_hours':6,"


def new_logic(old):
    if old.count(OLDW) != 1:
        raise SystemExit('r24 warranty tuple not found exactly once')
    return old.replace(OLDW, NEWW, 1)


def main(root, apply, hist):
    root = Path(root).resolve()
    if (root == LIVE.resolve()) != apply:
        raise SystemExit('live root needs --apply; --apply only on the live root')
    d = root / 'tools' / NAME
    got = {f: sha(d / f) for f in PRE}
    if got != PRE or json.loads((d / 'forge.json').read_text(encoding='utf-8')).get('version') != 13:
        raise SystemExit('preimage mismatch: %s' % got)
    if (root / 'tools/.deprecated' / (NAME + '@13')).exists():
        raise SystemExit('deprecated @13 slot exists')
    if (root / 'evaluation/price-and-demand-claude/frozen-checkout-v9.py').read_text(encoding='utf-8').count("'warranty_hours':0,") != 1:
        raise SystemExit('v9 warranty literal not found exactly once')
    regp = root / REGISTRY
    reg_old = regp.read_bytes()
    reg = json.loads(reg_old)
    stale = [k for k, e in reg['checkout_registry'].items() if e.get('logic_sha256') != PRE['logic.py']]
    if stale:
        raise SystemExit('registry entries not on the v13 wrapper hash: %s' % stale)
    keep = HERE / ('preserved_r41' if apply else 'preserved_r41_rehearsal') / NAME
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
    assert tb.tools[NAME]['version'] == 13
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
    tmp = Path(str(regp) + '.r42.tmp')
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
           'deprecated_v13_kept': all((root / 'tools/.deprecated' / (NAME + '@13') / f).exists() for f in PRE),
           'reload_ok': NAME in ak.Toolbox(root, ctx).tools}
    (HERE / ('FORGE_R42_RECEIPT.json' if apply else 'FORGE_R42_REHEARSAL.json')).write_text(
        json.dumps(rec, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(rec, indent=1, ensure_ascii=False))
    return 0 if rec['reload_ok'] and rec['permission_unchanged'] and rec['test_unchanged'] else 3


if __name__ == '__main__':
    a = sys.argv[1:]
    h = Path(a[a.index('--registry-history') + 1]) if '--registry-history' in a else WIN / 'registry_history'
    sys.exit(main(a[0], '--apply' in a, h))
