from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();needle="  for i,r in enumerate(R):";assert needle in s
 s=s.replace(needle,"  d=run({'text':'생선 재고 있나요?','task_id':'fish-test'},K());assert '가자미' in d.get('reply','') and not (d.get('data')or{}).get('checkout_jwt'),d\n"+needle);ast.parse(s);p.write_text(s);return {'length':len(s)}