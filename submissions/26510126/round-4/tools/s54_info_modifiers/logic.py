from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text();old="    found=[u for u in units if re.search(r'(?<![가-힣A-Za-z0-9])'+re.escape(term)+r'(?![가-힣A-Za-z0-9])',u.get('name','')) and info(u)]";new="    mods=[w for w in ('찌개용','냉장','냉동','구이용','볶음용','국거리') if w in t]\n    found=[u for u in units if re.search(r'(?<![가-힣A-Za-z0-9])'+re.escape(term)+r'(?![가-힣A-Za-z0-9])',u.get('name','')) and all(w in u.get('name','') for w in mods) and info(u)]";assert old in s;s=s.replace(old,new,1);ast.parse(s);Path('test_s54_info_modifiers.py' if kit.testing else str(p)).write_text(s);return {'ok':True}
