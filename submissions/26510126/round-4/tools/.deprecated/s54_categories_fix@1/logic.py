from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text();a="    found=[u for u in units if re.search(r'(?<![가-힣A-Za-z0-9])'+re.escape(term)+r'(?![가-힣A-Za-z0-9])',u.get('name','')) and info(u)]";b="    cats={'빵':('빵',),'생선':('가자미','고등어','생선')}\n    found=[u for u in units if (any(w in u.get('name','') for w in cats[term]) if term in cats else re.search(r'(?<![가-힣A-Za-z0-9])'+re.escape(term)+r'(?![가-힣A-Za-z0-9])',u.get('name',''))) and info(u)]";assert s.count(a)==1;s=s.replace(a,b);ast.parse(s);Path('test_s54_categories_fix.py' if kit.testing else str(p)).write_text(s);return {'ok':True}
