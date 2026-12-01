from pathlib import Path
import ast
def run(args,kit):
 s=Path('test_handler_choice_logic.py').read_text();old='if re.search(r"결제서",t) and re.search(r"부탁|보내|발급",t):';new='if re.search(r"결제서",t) and re.search(r"부탁|보내|발급",t) and not re.search(r"도\\s*있으면|도\\s*있나요|각각|품목별",t):';assert old in s;s=s.replace(old,new,1);ast.parse(s);Path('test_s54_multi_guard.py' if kit.testing else 'test_handler_choice_logic.py').write_text(s);return {'ok':True}
