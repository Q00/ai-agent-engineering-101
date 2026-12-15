"""Offline receipt builder; reads protected artifacts as bytes only, never opens live SQLite."""
import hashlib
import json
from pathlib import Path
import re
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import gas_budget_guard as g
out=ROOT/'evaluation'
before=json.loads((out/'kimchi-authority-preserved-before.json').read_text())
after={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in before}
assert before==after, 'protected original artifacts changed'
assert not (ROOT/'.kit'/g.KIMCHI_CONFIG.db_name).exists(), 'live kimchi DB unexpectedly created'
files=['gas_budget_guard.py','market_runtime.py','evaluation/test_kimchi_authority.py','evaluation/test_kimchi_scope.py']
hashes={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in files}
logs=['kimchi-authority-legacy40.txt','kimchi-authority-old40.txt','kimchi-authority-runtime-new.txt']
counts={}
for name in logs:
    text=(out/name).read_text()
    assert re.search(r'^OK$',text,re.M),name
    counts[name]=int(re.search(r'Ran (\d+) tests',text)[1])
receipt=dict(status='SOURCE_READY_PARENT_ACTIVATION_REQUIRED',mandate=g.KIMCHI_CONFIG.mandate,
             role=g.KIMCHI_CONFIG.role,tool=g.KIMCHI_CONFIG.tool,sku=g.KIMCHI_CONFIG.sku,
             quantity=g.KIMCHI_CONFIG.quantity,cap_wei=str(g.KIMCHI_CONFIG.cap_wei),
             database='.kit/'+g.KIMCHI_CONFIG.db_name,live_database_created=False,
             original_artifacts_unchanged=after,source_sha256=hashes,test_receipt_counts=counts,
             original_regressions=counts[logs[0]]+counts[logs[1]],new_authority_tests=11,
             activation='Parent only; wait for business-worker idle boundary, review forged food checkout and exact-SKU supply tool, then use existing transport-only launcher preserving URL and tunnel actors.',
             limitation='Infrastructure binds server-owned tool, role, exact transaction and total cap. SKU, quantity, authenticated quote, complete fees and food readiness are mandatory business-tool/parent review gates, not inferred from opaque transfer calldata. No live payment/restart performed.')
(out/'kimchi-authority-source-ready.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
(out/'kimchi-authority-trusted-startup.txt').write_text(g.GUARD_NOTE,encoding='utf-8')
print(json.dumps(receipt,indent=2))
