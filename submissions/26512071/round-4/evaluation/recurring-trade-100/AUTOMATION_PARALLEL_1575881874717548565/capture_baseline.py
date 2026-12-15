"""Read-only production evidence; task-local outputs only."""
import hashlib,json,sqlite3,datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
STAGE=Path(__file__).resolve().parent
names=['recurring_trade_guard.py','recurring_trade_runtime.py','demand_facts.py','conditional_restock.py','market_runtime.py','restock_price_integration.py','demand_pilot.py','tools/safe_restock_100/logic.py','tools/safe_restock_100/permission.yml','tools/demand_quote_guard_100/logic.py','tools/demand_quote_guard_100/permission.yml','tools/generic_sku_checkout/logic.py','tools/generic_sku_checkout/permission.yml','evaluation/recurring-trade-100/PARENT_ACTIVATION_C.json','.kit/recurring_trade_100_v1.sqlite3.init.json']
files={n:{'sha256':hashlib.sha256((ROOT/n).read_bytes()).hexdigest(),'bytes':(ROOT/n).stat().st_size} for n in names if (ROOT/n).is_file()}
con=sqlite3.connect((ROOT/'.kit/recurring_trade_100_v1.sqlite3').as_uri()+'?mode=ro',uri=True)
con.row_factory=sqlite3.Row
snapshot={t:[dict(r) for r in con.execute('SELECT * FROM '+t)] for t in ['authority','intents','outcomes']}
con.close()
spent=sum(int(r['total_wei']) for r in snapshot['intents'])
base={'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'files':files,'authority':snapshot['authority'],'intent_count':len(snapshot['intents']),'outcome_count':len(snapshot['outcomes']),'committed_all_in_wei':str(spent),'remaining_wei':str(100*10**18-spent),'snapshot_canonical_sha256':hashlib.sha256(json.dumps(snapshot,sort_keys=True,separators=(',',':')).encode()).hexdigest(),'parent_previous_remaining_wei':'82911180000000000000','read_only':True}
for name,data in [('SOURCE_BASELINE.json',base),('APPROVAL.json',{'message_id':'1575830041672032368','original_text':'아 확대 해','parent_interpretation':'추가예산 없이 기존 누적100tOKRW 한도 내 실제수요 확인된 다른 품목도 1개씩 매입','source':'OWNER_SCOPE_AMENDMENT.json','execution_accepted':False}),('CONSTRAINTS.json',{'no_new_budget':True,'same_database':'.kit/recurring_trade_100_v1.sqlite3','preserve_authority_init_anchor_intents_nonces_unknown':True,'original_guard_immutable':True,'review_seconds_minimum':1800,'units_per_admission':1,'unsold_per_sku_max':1,'unknown_halts_all':True,'all_in_lifetime_cap_wei':str(100*10**18),'market_AI_owns':['demand_interpretation','exact_catalog_SKU_selection','resale_price'],'engineering':'reject-only facts/routing/financial safety','unspecified_conditions':'preserve null, never fabricate customer consent/budget','forbidden':['live money','reservation','JWT','actor restart','live source replacement','cron','loan','below-cost','paid diagnostics','old forge gate reset'],'generation':'new scope-local at most 1 original forge + 1 explicitly admitted correction; no monetary authority','completion_consumer':'parent'})]:
 p=STAGE/name
 if p.exists(): raise RuntimeError('immutable early evidence exists: '+str(p))
 p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(base,ensure_ascii=False,indent=2))
