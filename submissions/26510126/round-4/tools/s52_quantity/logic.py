from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_s52_qty.txt' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:p.write_text('  if not re.search')
 s=p.read_text();needle='  if not re.search';assert needle in s
 s=s.replace(needle,'  if re.search(r"\\b[2-9]\\s*개",t):clean += " 조건"\n'+needle,1)
 if not kit.testing:ast.parse(s)
 p.write_text(s);return {'ok':True}
