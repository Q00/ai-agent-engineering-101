from pathlib import Path
import ast,io,tokenize
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text(); names={'inventory':'I','version':'v0','candidate':'candidate','monotonic':'monotonic','ensure_ascii':'ensure_ascii'}; tokens=list(tokenize.generate_tokens(io.StringIO(s).readline)); t=tokenize.untokenize([(x.type,names.get(x.string,x.string) if x.type==tokenize.NAME else x.string) for x in tokens]); t=ast.unparse(ast.parse(t)); p.write_text(t);return {'length':len(t)}
