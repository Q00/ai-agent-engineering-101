from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text();old="q not in {'찌개용','냉장','냉동','구이용','볶음용','국거리'}";assert old in s;s=s.replace(old,"q not in {'찌개용','냉장','냉동','구이용','볶음용','국거리','소포장'}",1);ast.parse(s);Path('test_s54_attribute.py' if kit.testing else str(p)).write_text(s);return {'ok':True}
