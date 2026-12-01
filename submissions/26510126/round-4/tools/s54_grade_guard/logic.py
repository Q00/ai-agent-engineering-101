from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_logic.py'); s=p.read_text(); old='if grades and (len(set(x.upper() for x in grades))!=1 or g.upper()!=grades[0].upper()):continue'; new="if grades and (re.search(r'[ABC]\\s*(?:등급)?\\s*(?:은|는|이|가|을|를)?\\s*(?:제외|말고|빼고|아닌)',t,re.I) or len(set(x.upper() for x in grades))!=1 or g.upper()!=grades[0].upper()):continue"; assert old in s; s=s.replace(old,new,1);ast.parse(s);Path('test_s54_grade_guard.py' if kit.testing else str(p)).write_text(s);return {'ok':True}
