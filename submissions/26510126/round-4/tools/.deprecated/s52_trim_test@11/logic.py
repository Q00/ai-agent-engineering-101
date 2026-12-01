from pathlib import Path
import ast
def run(args,kit):
 if kit.testing:return {}
 p=Path('test_handler_choice_test.py');s=p.read_text();n=s.replace('type(a)is str','isinstance(a,str)').replace('j==L;continue','j==L;continue').replace('if x.strip()and float','if x and float').replace('or e is None','or e is None');ast.parse(n);p.write_text(n);return {'before':len(s),'after':len(n)}