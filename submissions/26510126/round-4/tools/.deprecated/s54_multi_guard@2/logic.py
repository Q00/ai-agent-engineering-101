from pathlib import Path
import ast
def run(args,kit):
 s=Path('test_handler_choice_logic.py').read_text(); old='matches=[u for u in units if (named(u) or u in generic_match'; new='matches=[u for u in units if not re.search(r"말고|제외|빼고|아닌",t) and (named(u) or u in generic_match'; assert old in s; s=s.replace(old,new,1);ast.parse(s);Path('test_s54_multi_guard.py' if kit.testing else 'test_handler_choice_logic.py').write_text(s);return {'ok':True}
