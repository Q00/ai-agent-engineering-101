from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();s=s.replace("g=dict.get;", "a0=lambda t:{'text':t,'task_id':'x'};g=dict.get;");s=s.replace("{'text':'생선 재고 있나요?','task_id':'x'}","a0('생선 재고 있나요?')").replace("{'text':r.get('text',''),'task_id':'x'}","a0(r.get('text',''))");ast.parse(s);p.write_text(s);return {'length':len(s)}