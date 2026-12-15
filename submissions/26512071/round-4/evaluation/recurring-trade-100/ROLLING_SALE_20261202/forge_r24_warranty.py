"""ROLLING_SALE round 24 (owner chat 2026-12-03 "Yes, 6-hour warranty"). Market data: 60% of goods sales carry a
warranty (mostly 72 h); every one of 32 breakages happened 0-6 h after sale; no shop refunded any. Owner choice: an
HONEST 6 h warranty on goods only (food stays 0). Refunds are never automatic: each breakage is reported to the owner,
who approves each refund.
Fix (forge part):
 1. OFFICIAL kit forge generic_sku_checkout v12 (agent_kit.Toolbox.forge): the wrapper applies ONE more exact patch to
    the hash-checked v6 source - v6 gets one extra exact patch for the frozen v9 source,
        'warranty_hours':0,  ->  'warranty_hours':(6 if CONFIG_KIND=='goods' else 0),
    with CONFIG_KIND = the registry entry kind v6 already reads and checks against the unit (count exactly 1 each,
    else source_mismatch). Nothing else in the wrapper, v6, v9, test.py or permission changes.
 2. Registry migration in the same lock (as r17): every checkout_registry entry on the v11 hash moves to the v12 hash.
 The sale guard (sale_native Permit) must bind the same warranty: patch_r24_warranty.py, adopted in the SAME transition.
usage: forge_r24_warranty.py ROOT [--apply] [--registry-history DIR]"""
import hashlib, json, os, shutil, sys, time
from pathlib import Path

KIT = Path('C:/Users/qkrgk/Projects/agent-course-round4/scripts/round4')
LIVE = Path('C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4')
WIN = Path('C:/Users/qkrgk/AppData/Local/hermes/operational-approvals/round4_rolling_sale_v1')
HERE = Path(__file__).resolve().parent
NAME = 'generic_sku_checkout'
REGISTRY = 'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json'
V6 = 'tools/.deprecated/generic_sku_checkout@6/logic.py'
PRE = {'permission.yml': 'fed5ed01446ea3acd483ba2aec74c1ebd33ab4524a5e14713bea894f7323026f',
       'logic.py': 'fb01713dffafa349265c21f198348a0b944f8e5030b349f61a28002f020abed6',
       'test.py': 'dbb4cb6d1727d8e52db80c43cb45c4b8bbd643b6b0478d4227131c01af990e91'}
ANCHOR = "        s = s.replace(KX, '', 1)\n"
INSERT = r'''        WX = '  for old,new in patches:'     # r24: 6 h warranty on goods (owner chat "Yes, 6-hour warranty")
        NX = "  ns={'CONFIG_SKU':sku,"
        if s.count(WX) != 1 or s.count(NX) != 1:
            return {'status': 'rejected', 'reason': 'source_mismatch'}
        s = s.replace(WX, "  patches.append((\"'warranty_hours':0,\", \"'warranty_hours':(6 if CONFIG_KIND=='goods' else 0),\"))\n" + WX, 1)
        s = s.replace(NX, "  ns={'CONFIG_KIND':kind,'CONFIG_SKU':sku,", 1)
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
    nl = next((n for n in ('\r\r\n', '\r\n', '\n') if old.count(ANCHOR.replace('\n', n)) == 1), '\n')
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
    if got != PRE or json.loads((d / 'forge.json').read_text(encoding='utf-8')).get('version') != 11:
        raise SystemExit('preimage mismatch: %s' % got)
    if (root / 'tools/.deprecated' / (NAME + '@11')).exists():
        raise SystemExit('deprecated @11 slot exists')
    v6 = (root / V6).read_text(encoding='utf-8')
    if v6.count('  for old,new in patches:') != 1 or v6.count("  ns={'CONFIG_SKU':sku,") != 1:
        raise SystemExit('v6 anchors not found exactly once')
    if (root / 'evaluation/price-and-demand-claude/frozen-checkout-v9.py').read_text(encoding='utf-8').count("'warranty_hours':0,") != 1:
        raise SystemExit('v9 warranty literal not found exactly once')
    regp = root / REGISTRY
    reg_old = regp.read_bytes()
    reg = json.loads(reg_old)
    stale = [k for k, e in reg['checkout_registry'].items() if e.get('logic_sha256') != PRE['logic.py']]
    if stale:
        raise SystemExit('registry entries not on the v11 wrapper hash: %s' % stale)
    keep = HERE / ('preserved_r23' if apply else 'preserved_r23_rehearsal') / NAME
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
    assert tb.tools[NAME]['version'] == 11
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
    tmp = Path(str(regp) + '.r24.tmp')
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
           'deprecated_v11_kept': all((root / 'tools/.deprecated' / (NAME + '@11') / f).exists() for f in PRE),
           'reload_ok': NAME in ak.Toolbox(root, ctx).tools}
    (HERE / ('FORGE_R24_RECEIPT.json' if apply else 'FORGE_R24_REHEARSAL.json')).write_text(
        json.dumps(rec, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(rec, indent=1, ensure_ascii=False))
    return 0 if rec['reload_ok'] and rec['permission_unchanged'] and rec['test_unchanged'] else 3


if __name__ == '__main__':
    a = sys.argv[1:]
    h = Path(a[a.index('--registry-history') + 1]) if '--registry-history' in a else WIN / 'registry_history'
    sys.exit(main(a[0], '--apply' in a, h))
