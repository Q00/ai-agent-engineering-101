"""소유 스냅샷: 보호 소스와 금융 상태 파일의 sha256 (키/비밀은 읽지 않음). argv: out.json"""
import hashlib, json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]
FILES = ['tools/safe_restock_100/logic.py', 'tools/safe_restock_100/permission.yml', 'tools/safe_restock_100/test.py',
         'tools/safe_restock_100/forge.json', 'tools/.deprecated/safe_restock_100@5/logic.py',
         'tools/.deprecated/safe_restock_100@5/permission.yml', 'recurring_trade_guard.py', 'recurring_trade_runtime.py',
         'market_runtime.py', 'gas_budget_guard.py', 'demand_pilot.py', 'demand_pilot_guard.py',
         'restock_price_integration.py', 'evaluation/recurring-trade-100/OWNER_APPROVAL.json',
         'evaluation/recurring-trade-100/PARENT_ACTIVATION_C.json', '.kit/recurring_trade_100_v1.sqlite3',
         'checkout_journal.json', 'checkout_issued.json', 'checkout_reservation.json', 'checkout_preintent.json']
DIRS = ['restock_records', 'demand_checkout_records', 'demand_supply_records', 'evaluation/recurring-trade-100/demand_tickets']
def h(p):
    try:
        return hashlib.sha256(p.read_bytes()).hexdigest()
    except OSError:
        return None
out = {'at': time.time(), 'root': str(ROOT), 'files': {f: h(ROOT / f) for f in FILES}, 'dirs': {},
       'tools_dirs': sorted(d.name for d in (ROOT / 'tools').iterdir() if d.is_dir())}
for d in DIRS:
    p = ROOT / d
    out['dirs'][d] = {x.name: h(x) for x in sorted(p.iterdir()) if x.is_file()} if p.is_dir() else None
Path(sys.argv[1]).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding='utf-8')
print(json.dumps({'files_present': sum(v is not None for v in out['files'].values()), 'tools': len(out['tools_dirs'])}))
