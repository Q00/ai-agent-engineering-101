from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text().replace('kit.h(', 'kit.token(').replace('def h(self,z):', 'def token(self,z):');ast.parse(s)
 if not kit.testing:p.write_text(s)
 return {'length':len(s),'restored': 'kit.token(' in s and 'def token(self,z)' in s}