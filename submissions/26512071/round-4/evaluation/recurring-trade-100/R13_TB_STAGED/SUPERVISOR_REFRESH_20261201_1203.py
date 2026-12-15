"""Consume exact live prepare refusal without racing the parent-owned activation."""
from pathlib import Path
import json
D=Path(__file__).resolve().parent
p=D/'SALE_NATIVE_OPUS_20261201/completion_receipts/boot_composition/PARENT_LIVE_NATIVE_PREPARE_IMPORTFIX.txt'
live=json.loads(p.read_text(encoding='utf-8'))
assert live == {'http':409,'ok':False,'error':'foreign_inventory_context_field','error_class':'ValueError'}, 'Changed receipt requires fresh inspection'
s=(D/'SUPERVISOR_REFRESH_20261201_1151.py').read_text(encoding='utf-8')
s=s.replace("'SALE_NATIVE_OPUS_20261201/completion_receipts/boot_composition/PARENT_READONLY_APPROVED_PREFLIGHT.txt'", "'SALE_NATIVE_OPUS_20261201/completion_receipts/boot_composition/PARENT_READONLY_APPROVED_PREFLIGHT.txt','SALE_NATIVE_OPUS_20261201/completion_receipts/boot_composition/PARENT_LIVE_NATIVE_PREPARE_IMPORTFIX.txt'")
a=s.index('    reason='); b=s.index('    receipt=',a)
s=s[:a]+'''    reason=('Task-owned author live; no duplicate or source race.' if authors else 'Consumed parent real native-prepare readback: HTTP409 ok=false foreign_inventory_context_field / ValueError. Import repair did not establish genuine native proposal readiness. Existing parent owns the freshly restarted actor and native source adoption; no handoff exists to race or overwrite that transition. Exact prior HMC author already exhausted its scoped invocation and must not be relaunched. Record this new refusal for the owning parent; do not repeatedly pay for the same unresolved path. Financial UNKNOWN remains an independent all-stop: no payment, reserve release, buy-cron resume or one-shot. Public maintenance must stay until real native proposal, official choose-P-or-HOLD, and exact sale-gate acceptance. Sales were not reread this tick and are not reported as zero.')
    phase='ACTIVE_AUTHOR_NO_DUPLICATE' if authors else 'LIVE_NATIVE_PREPARE_409_PARENT_SOURCE_OWNED_UNKNOWN_STOP'
'''+s[b:]
s=s.replace("next_action='Consume exact parent readonly actor-adoption and fresh-native receipts when complete; preserve separate source ownership and UNKNOWN all-stop. No capped-author relaunch, financial retry or reserve release.'", "next_action='Owning parent must inspect the exact foreign_inventory_context_field counterexample and provide corrected native-prepare evidence or explicit source handoff. Do not duplicate the capped author or race ongoing parent adoption. Keep UNKNOWN and maintenance closed.'")
exec(compile(s,str(D/'SUPERVISOR_REFRESH_20261201_1151.py'),'exec'),globals())
