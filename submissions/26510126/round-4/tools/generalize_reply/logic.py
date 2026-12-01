from pathlib import Path
import re,ast
def run(args,kit):
 p=Path('test_generalize_copy.txt' if kit.testing else 'test_handler_choice_logic.py');s=p.read_text();s,n=re.subn(r"\+ \(\(' 튀김소보로: '.+?if '튀김소보로' in t else ''\)","",s);ast.parse(s);p.write_text(s);return {'changes':n,'length':len(s)}