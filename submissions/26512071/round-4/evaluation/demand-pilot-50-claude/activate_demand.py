"""PARENT-ONLY controlled activation of demand-led-small-lot-50-v1. The author never runs --init/--apply/--accept.

  (no args) : verify pinned hashes, compile the exact patch in memory, write nothing
  --init    : explicit one-time provisioning of .kit/demand_led_small_lot_50_v1.sqlite3 + immutable init marker
  --apply   : patch market_runtime.py from exactly RUNTIME_SHA to exactly POST_SHA (anything else is refused)
  --accept EXECUTOR_TOOL ISSUER_TOOL SKU PRICE [SKU PRICE ...] : requires runtime == POST_SHA and a provisioned
            authority; writes PARENT_ACTIVATION.json binding guard/pilot hashes, init_id, the on-disk executor and
            issuer logic.py hashes and the per-SKU sale price. Then restart the actor with the owned launcher.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
RUNTIME_SHA = 'd64e1753ee98b94914cb2f2e3cebf6791de1cdd1703ea1cf1ff42c55ab454f83'   # generation note only (inert)
POST_SHA = 'c362837df755c1d2df974b4d0a5eb33773104b66e1f7ab7ec990379c36ffebc7'      # + gated execution route/note
PATCHES = [
    ('+demand_pilot.GENERATION_NOTE)', '+demand_pilot.GENERATION_NOTE+demand_pilot.active_note(self.root))'),
    ('kit.Mind, kit.Signer = GuardMind, gas_budget_guard.guarded_signer(original_signer)',
     'kit.Mind, kit.Signer = GuardMind, demand_pilot.signer(gas_budget_guard.guarded_signer(original_signer), '
     'original_signer)'),
]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def patched():
    """(source, already): only the exact reviewed pre- or post-patch bytes are accepted; lookalikes are refused."""
    raw = (ROOT/'market_runtime.py').read_bytes()
    h = hashlib.sha256(raw).hexdigest()
    if h == POST_SHA:
        return raw.decode('utf-8'), True
    if h != RUNTIME_SHA:
        raise SystemExit(f'market_runtime.py is {h}, neither the reviewed pre- nor post-patch bytes; refuse')
    src = raw.decode('utf-8')
    for old, new in PATCHES:
        if src.count(old) != 1:
            raise SystemExit(f'anchor not unique: {old!r}')
        src = src.replace(old, new)
    if hashlib.sha256(src.encode('utf-8')).hexdigest() != POST_SHA:
        raise SystemExit('patched bytes differ from the reviewed POST_SHA; refuse')
    compile(src, 'market_runtime.py', 'exec')
    return src, False


# Exact market-authored bodies independently audited by test_market_tools.py (permission-only upgrade allowed).
REVIEWED_TOOL_SHA = {'safe_supply_demand': 'aac93bf268c9b86a895ab774a9cc036de656efe6cdcab82f1636ff1ce7a4aea6', 'generic_sku_checkout': '8646abc77848b0627dbc58e635a63e6494a6fae901046fa508d3ff4dbba1598a'}
ENTRY = re.compile(r'(G[0-9a-fA-F]{8}):(goods|food):([1-9][0-9]{0,6})')


def accept(root, executor, issuer, entries, init_id, guard_sha256, pilot_sha256, reviewed=None):
    """Bind the activation to the reviewed executor/issuer bytes and create each SKU's issuer journal EXCLUSIVELY
    once. entries: 'SKU:KIND:PRICE_CREDITS' (max 3). Refuses re-acceptance, existing journals, G02, wrong hashes."""
    import demand_pilot as dp
    import demand_pilot_guard as dg
    root = Path(root)
    reviewed = REVIEWED_TOOL_SHA if reviewed is None else reviewed
    if (executor, issuer) != ('safe_supply_demand', 'generic_sku_checkout'):
        raise SystemExit('only the audited executor/issuer are accepted')
    tool_sha = {t: sha(root/'tools'/t/'logic.py') for t in (executor, issuer)}
    if any(reviewed.get(t) != h for t, h in tool_sha.items()):
        raise SystemExit(f'tool bytes {tool_sha} are not the parent-reviewed hashes {reviewed}')
    prior = root/dp.ACTIVATION
    if prior.exists() and json.loads(prior.read_text(encoding='utf-8')).get('accepted') is not False:
        raise SystemExit('an activation already exists; never re-accept')
    parsed = [ENTRY.fullmatch(e) for e in entries]
    if not entries or len(entries) > dg.MAX_INTENTS or not all(parsed) \
            or len({m[1] for m in parsed}) != len(parsed) or any(m[1] == 'G02f9f99c' for m in parsed):
        raise SystemExit('need 1..3 distinct SKU:goods|food:PRICE entries (G02f9f99c keeps its own route)')
    jdir = root/'demand_checkout_records'
    if any((jdir/f'{m[1]}.json').exists() or (jdir/f'{m[1]}.json.lock').exists() for m in parsed):
        raise SystemExit('an issuer journal already exists; never re-initialize consumed state')
    jdir.mkdir(exist_ok=True)
    reg = {}
    for m in parsed:
        jid = 'dj_' + secrets.token_hex(16)
        with open(jdir/f'{m[1]}.json', 'x', encoding='utf-8') as f:        # exclusive create
            json.dump(dict(schema='demand-checkout-journal-v1', sku=m[1], journal_id=jid, reservations={}), f)
            f.flush()
            os.fsync(f.fileno())
        reg[m[1]] = dict(tool=issuer, logic_sha256=tool_sha[issuer], price_credits=int(m[3]), journal_id=jid,
                         kind=m[2])
    a = dict(schema=dp.ACTIVATION_SCHEMA, mandate_id=dg.MANDATE_ID, accepted=True, init_id=init_id,
             guard_sha256=guard_sha256, pilot_sha256=pilot_sha256, executor_logic_sha256=[tool_sha[executor]],
             checkout_registry=reg)
    prior.parent.mkdir(parents=True, exist_ok=True)
    prior.write_text(json.dumps(a, indent=1), encoding='utf-8')
    return a


def main(argv):
    import demand_pilot as dp
    import demand_pilot_guard as dg
    src, already = patched()
    ledger = dg.DemandLedger(ROOT)
    out = dict(runtime_sha_now=sha(ROOT/'market_runtime.py'), already_patched=already, post_sha=POST_SHA,
               guard_sha256=sha(ROOT/'demand_pilot_guard.py'), pilot_sha256=sha(ROOT/'demand_pilot.py'),
               init_id=ledger.init_id(), snapshot=ledger.snapshot() if ledger.init_id() or not ledger.path.exists()
               else 'DB without marker: HOLD')
    if argv[:1] == ['--init']:
        out['init_id'] = ledger.initialize()
    elif argv[:1] == ['--apply']:
        if not already:
            (ROOT/'market_runtime.py').write_bytes(src.encode('utf-8'))
        out['applied'] = sha(ROOT/'market_runtime.py') == POST_SHA
    elif argv[:1] == ['--accept']:
        if not already or out['init_id'] is None:
            raise SystemExit('accept needs the applied POST_SHA runtime and a provisioned authority (--init)')
        a = accept(ROOT, argv[1], argv[2], argv[3:], out['init_id'], out['guard_sha256'], out['pilot_sha256'])
        out.update(activation=a, loads=dp.load_activation(ROOT) is not None)
    print(json.dumps(out, indent=1, default=str))


if __name__ == '__main__':
    main(sys.argv[1:])
