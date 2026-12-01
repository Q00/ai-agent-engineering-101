from pathlib import Path
import tokenize,io,ast

def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();mapping={'price':'b','token':'h','uid':'l','now':'m'}
 ts=list(tokenize.generate_tokens(io.StringIO(s).readline));new=[t._replace(string=mapping.get(t.string,t.string)) if t.type==tokenize.NAME else t for t in ts];out=tokenize.untokenize(new);ast.parse(out)
 if not kit.testing:p.write_text(out)
 return {'before':len(s),'after':len(out)}