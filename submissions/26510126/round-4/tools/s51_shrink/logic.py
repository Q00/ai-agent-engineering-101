import io,tokenize,ast
from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_logic.py'); s=p.read_text(); toks=list(tokenize.generate_tokens(io.StringIO(s).readline)); out=[]
 for t in toks:
  if t.type in (tokenize.COMMENT,tokenize.NL):continue
  out.append((t.type,t.string))
 z=tokenize.untokenize(out); ast.parse(z)
 if len(z)<len(s):p.write_text(z)
 return {'before':len(s),'after':len(z),'written':len(z)<len(s)}