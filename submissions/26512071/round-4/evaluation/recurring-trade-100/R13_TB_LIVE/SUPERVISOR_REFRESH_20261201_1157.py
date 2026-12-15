"""One read-only coordination receipt; no trading, deployment or provider requests."""
from pathlib import Path
p=Path(__file__).resolve().parent/'SUPERVISOR_REFRESH_20261201_1151.py'
s=p.read_text(encoding='utf-8')
s=s.replace("'SALE_NATIVE_OPUS_20261201/completion_receipts/boot_composition/PARENT_READONLY_APPROVED_PREFLIGHT.txt'", "'SALE_NATIVE_OPUS_20261201/completion_receipts/boot_composition/PARENT_READONLY_APPROVED_PREFLIGHT.txt','SALE_NATIVE_OPUS_20261201/completion_receipts/boot_composition/PARENT_LIVE_NATIVE_PREPARE.txt','SALE_NATIVE_OPUS_20261201/completion_receipts/boot_composition/PARENT_FRESH_TRANSPORT_IMPORT_RED.txt','SALE_NATIVE_OPUS_20261201/test_native_candidate_evidence.py'")
a=s.index('    reason='); b=s.index('    receipt=',a)
s=s[:a]+'''    reason=('No duplicate author: verified task-owned native CLI remains live.' if authors else 'Parent readonly adoption created a fresh HOLD actor generation, but exact live native prepare returned HTTP409 native_prepare_failed/ModuleNotFoundError. Parent independently reproduced the same fresh-import defect in PARENT_FRESH_TRANSPORT_IMPORT_RED.txt; test source was updated immediately before that receipt. This source remains separately parent-owned with no handoff to this consumer. Do not race parent edits or relaunch the already capped HMC correction. Financial UNKNOWN remains unresolved; purchases, reserve release and cron resume remain prohibited. Sale publication remains blocked; no quote or settlement success is inferred.')
    phase='ACTIVE_AUTHOR_NO_DUPLICATE' if authors else 'PARENT_FRESH_IMPORT_REPAIR_FINANCE_UNKNOWN_STOP'
'''+s[b:]
s=s.replace("next_action='Consume exact parent readonly actor-adoption and fresh-native receipts when complete; preserve separate source ownership and UNKNOWN all-stop. No capped-author relaunch, financial retry or reserve release.'", "next_action='Consume parent-owned fresh-import correction and exact green regression before any source approval or actor transition; then require genuine native prepare and official choose-P-or-HOLD. Preserve UNKNOWN, original ledger and capped-author limit; no financial retries.'")
exec(compile(s,str(p),'exec'),globals())
