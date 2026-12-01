from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_s52_guard.txt' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:p.write_text("if True:\n pass\n")
 s=p.read_text();old='if re.search(r"결제서",t) and re.search(r"보내|발급|부탁",t)';new='if not re.search(r"치약|세탁세제",t) and re.search(r"결제서",t) and re.search(r"보내|발급|부탁",t)'
 if not kit.testing: assert old in s;s=s.replace(old,new,1)
 ast.parse(s);p.write_text(s);return {'ok':True}
