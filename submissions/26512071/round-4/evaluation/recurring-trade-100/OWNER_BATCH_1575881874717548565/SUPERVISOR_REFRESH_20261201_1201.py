"""Consume fresh parent receipt; no actor/financial/provider mutation."""
from pathlib import Path
import json
D=Path(__file__).resolve().parent
counts_path=D/'SALE_NATIVE_OPUS_20261201/completion_receipts/boot_composition/PARENT_FRESH_IMPORT_FINAL_COUNTS.json'
counts=json.loads(counts_path.read_text(encoding='utf-8'))
ids={i for g in counts['groups'] for i in g['ids']}
assert counts['green'] is True and all(g['exit']==0 for g in counts['groups'])
assert len(ids)==counts['distinct']
s=(D/'SUPERVISOR_REFRESH_20261201_1151.py').read_text(encoding='utf-8')
s=s.replace("'SALE_NATIVE_OPUS_20261201/completion_receipts/boot_composition/PARENT_READONLY_APPROVED_PREFLIGHT.txt'", "'SALE_NATIVE_OPUS_20261201/completion_receipts/boot_composition/PARENT_READONLY_APPROVED_PREFLIGHT.txt','SALE_NATIVE_OPUS_20261201/completion_receipts/boot_composition/PARENT_FRESH_IMPORT_FINAL_COUNTS.json','SALE_NATIVE_OPUS_20261201/native_candidate_evidence.py','decision_transport_launch.py'")
a=s.index('    reason='); b=s.index('    receipt=',a)
s=s[:a]+'''    reason=('Task-owned author live: no duplicate author or source race.' if authors else 'Consumed new parent PARENT_FRESH_IMPORT_FINAL_COUNTS.json: all six groups exit0, 155 programmatically distinct cases. This consumer independently executed the exact fresh-import regression under isolated project Python: PASS, one case, no model or financial call. The earlier ModuleNotFoundError blocker is now corrected on disk; actor identity is refreshed in this receipt, but loaded-source and successful live native-prepare acceptance are NOT established by PID observation alone. Parent owns ongoing readonly actor/source adoption and has supplied no ownership handoff. Do not race that transition or relaunch the already capped HMC author. Financial UNKNOWN remains unresolved; no purchases, reserve release or cron resume. Sale publication remains blocked until genuine native prepare, official choose-P-or-HOLD and exact sale-gate acceptance. No safe production transition currently admitted to this consumer.')
    phase='ACTIVE_AUTHOR_NO_DUPLICATE' if authors else 'FRESH_IMPORT_GREEN_PARENT_OWNS_RUNTIME_ADOPTION_UNKNOWN_STOP'
'''+s[b:]
s=s.replace("next_action='Consume exact parent readonly actor-adoption and fresh-native receipts when complete; preserve separate source ownership and UNKNOWN all-stop. No capped-author relaunch, financial retry or reserve release.'", "next_action='Consume exact parent-owned refreshed actor PID/birth and live native-prepare receipt; do not repeat corrected import repair or capped author. Require official selection and sale-gate acceptance before publication; preserve UNKNOWN all-stop.'")
exec(compile(s,str(D/'SUPERVISOR_REFRESH_20261201_1151.py'),'exec'),globals())
