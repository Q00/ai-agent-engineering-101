from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text();a=s.index("    grades=re.findall(");b=s.index("    lines.append(q+(' 재고 있음",a);s=s[:a]+s[b:];ast.parse(s);Path('test_s54_revert.py' if kit.testing else str(p)).write_text(s);return {'ok':True}
