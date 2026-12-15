"""ROLLING_SALE round 25 (owner chat 2026-12-03 "3% for past buyers").
Forge part: OFFICIAL kit forge generic_sku_checkout v13. The wrapper applies ONE more exact patch to the hash-checked
v6 source, right after v6 computes its price:
    lp = args['data'].get('loyalty_price'); if present it must be an int with 0 < lp <= price (else fail), then price = lp
so the tool can only LOWER the price, never raise it. Which buyer gets it and how much is decided by the sale service
+ gate (past buyer of a settled sale, 3%, never below the unit floor); the sale guard still binds the signed price to
the gate's permit price. Nothing else in the wrapper, v6, v9, test.py or permission changes. Registry migrated
v12 -> v13 in the same lock (as r17/r24).
usage: forge_r25_loyalty.py ROOT [--apply] [--registry-history DIR]"""
import hashlib, json, os, shutil, sys, time
from pathlib import Path

KIT = Path('C:/Users/qkrgk/Projects/agent-course-round4/scripts/round4')
LIVE = Path('C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4')
WIN = Path('C:/Users/qkrgk/AppData/Local/hermes/operational-approvals/round4_rolling_sale_v1')
HERE = Path(__file__).resolve().parent
NAME = 'generic_sku_checkout'
REGISTRY = 'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'
V6 = 'tools/.deprecated/generic_sku_checkout@6/logic.py'
PRE = {'permission.yml': 'baefbf66bb99e410d94a326da4526ccbe93b47e291d0d06e5e45f69da930f9f4',
       'logic.py': 'cd094248637f8f42a04580d01fe303ad67ce33eb3d34d3a9c522b00245f9c7df',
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


def new_logic(old):
    # r24: the live v11 file ends lines with \r\r\n (kit forge wrote CRLF in text mode); use whatever matches once
    nl = next((n for n in ('\r\r\r\n', '\r\r\n', '\r\n', '\n') if old.count(ANCHOR.replace('\n', n)) == 1), '\n')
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
    if got != PRE or json.loads((d / 'forge.json').read_text(encoding='utf-8')).get('version') != 12:
        raise SystemExit('preimage mismatch: %s' % got)
    if (root / 'tools/.deprecated' / (NAME + '@12')).exists():
        raise SystemExit('deprecated @12 slot exists')
    v6 = (root / V6).read_text(encoding='utf-8')
    if v6.count('  price=P(args,kit,sku,path,legacy)') != 1:
        raise SystemExit('v6 price anchor not found exactly once')
    regp = root / REGISTRY
    reg_old = regp.read_bytes()
    reg = json.loads(reg_old)
    stale = [k for k, e in reg['checkout_registry'].items() if e.get('logic_sha256') != PRE['logic.py']]
    if stale:
        raise SystemExit('registry entries not on the v12 wrapper hash: %s' % stale)
    keep = HERE / ('preserved_r24' if apply else 'preserved_r24_rehearsal') / NAME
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
    assert tb.tools[NAME]['version'] == 12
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
    tmp = Path(str(regp) + '.r25.tmp')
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
           'deprecated_v12_kept': all((root / 'tools/.deprecated' / (NAME + '@12') / f).exists() for f in PRE),
           'reload_ok': NAME in ak.Toolbox(root, ctx).tools}
    (HERE / ('FORGE_R25_RECEIPT.json' if apply else 'FORGE_R25_REHEARSAL.json')).write_text(
        json.dumps(rec, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(rec, indent=1, ensure_ascii=False))
    return 0 if rec['reload_ok'] and rec['permission_unchanged'] and rec['test_unchanged'] else 3


if __name__ == '__main__':
    a = sys.argv[1:]
    h = Path(a[a.index('--registry-history') + 1]) if '--registry-history' in a else WIN / 'registry_history'
    sys.exit(main(a[0], '--apply' in a, h))
