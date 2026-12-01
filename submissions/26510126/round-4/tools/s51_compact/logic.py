import ast,tokenize,io
from pathlib import Path
def run(args,kit):
 s='def f(x):\n return x\n' if kit.testing else Path('test_handler_choice_logic.py').read_text()
 # Remove comments and compress independent whitespace, preserving Python tokenization.
 z=list(tokenize.generate_tokens(io.StringIO(s).readline)); out=tokenize.untokenize([x for x in z if x.type!=tokenize.COMMENT]); a=ast.unparse(ast.parse(out)); compile(a,'candidate','exec')
 Path('test_s51_compact.txt').write_text(a);return {'original':len(s),'compact':len(a)}