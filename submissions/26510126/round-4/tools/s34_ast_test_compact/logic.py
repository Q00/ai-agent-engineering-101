import ast
from pathlib import Path
def run(args,kit):
 p=Path('test_ast_fixture.py' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text('x = 1\n')
 s=p.read_text(); t=ast.parse(s); n=ast.unparse(t)+'\n'; assert ast.dump(ast.parse(n),include_attributes=False)==ast.dump(t,include_attributes=False); changed=len(n)<len(s)
 if changed:p.write_text(n)
 return {'before':len(s),'after':len(n) if changed else len(s),'changed':changed}
