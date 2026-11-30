import ast
from pathlib import Path
def run(args,kit):
 d={}
 for x in ('logic','test'):
  s=Path('test_handler_choice_'+x+'.py').read_text(); d[x]=[len(s),len(ast.unparse(ast.parse(s)))]
 return d