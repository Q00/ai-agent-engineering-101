"""Parent-only one-time provision after independent StageA acceptance; NO trade or activation."""
from pathlib import Path
import hashlib,json,sys
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
import recurring_trade_guard as g

def main():
 expected=json.loads((HERE/'RESULT-A.json').read_text())['raw_sha256']['recurring_trade_guard.py']
 if hashlib.sha256((ROOT/'recurring_trade_guard.py').read_bytes()).hexdigest()!=expected:raise RuntimeError('guard_source_drift')
 if not g.approval_matches(HERE/'OWNER_APPROVAL.json'):raise RuntimeError('owner_scope_mismatch')
 if 'Ran 27 tests'not in(HERE/'PARENT_A_GREEN.txt').read_text() or '\nOK\n'not in(HERE/'PARENT_A_GREEN.txt').read_text():raise RuntimeError('missing_independent_guard_pass')
 mutations=(HERE/'PARENT_A_MUTANTS_FULL.txt').read_text().splitlines()
 if len(mutations)!=10 or not all(' KILLED 'in x for x in mutations):raise RuntimeError('mutation_acceptance_missing')
 protected=json.loads((HERE/'PARENT_PROTECTED_BEFORE.json').read_text())
 if not all(hashlib.sha256((ROOT/k).read_bytes()).hexdigest()==v for k,v in protected.items()):raise RuntimeError('protected_history_changed_review_needed')
 ledger=g.RecurringLedger(ROOT)
 if ledger.path.exists() or ledger.marker.exists():raise RuntimeError('authority_exists_do_not_reinitialize')
 ledger.initialize();identity=ledger.init_id()
 if not identity:raise RuntimeError('new_authority_identity_missing')
 live=g.RecurringLedger(ROOT,expect_init_id=identity);snapshot=live.snapshot()
 record={'schema':'recurring-trade-parent-provision-v1','init_id':identity,'guard_sha256':expected,'scope':g.SCOPE,'snapshot':snapshot,'execution_accepted':False,'schedule_accepted':False,'old_history_hashes_unchanged':True}
 (HERE/'PARENT_PROVISIONED.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
 print('NEW_100_LIFETIME_AUTHORITY_PROVISIONED_ONCE; EXECUTION_NOT_ACTIVE; OLD_HISTORY_PRESERVED')
if __name__=='__main__':main()
