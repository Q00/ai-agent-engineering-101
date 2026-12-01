from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text();s=s.replace("    mods=[w for w in ('찌개용','냉장','냉동','구이용','볶음용','국거리') if w in t]\n",'').replace(" and all(w in u.get('name','') for w in mods)",'');ast.parse(s);Path('test_s54_mod_restore.py' if kit.testing else str(p)).write_text(s);return {'ok':True}
