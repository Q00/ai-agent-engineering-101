from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_logic.py'); s=p.read_text(); a=s.index('  liveids={'); b=s.index('  available=',a); removed=s[a:b]; assert "kit.market+'/api/ledger'" in removed and "checkout_locks.json" in removed; n=s[:a]+s[b:]; ast.parse(n); p.write_text(n); return {'removed_bytes':len(removed),'remaining_bytes':len(n),'ledger_in_candidate':'/api/ledger' in n}
