from pathlib import Path
import ast,tokenize,io
M={'read':'q','inv':'v','us':'U','pr':'P','lk':'L','hd':'H','lb':'B','rs':'R','spec':'S','live':'V','role':'z','payload':'y','cs':'C','row':'r','lab':'b','ac':'a','nm':'n','fn':'f','pa':'h','obj':'o','st':'s','out':'d','dt':'t','tok':'k','up':'j','exp':'e','co':'c','item':'m','reply':'w'}
class Rename(ast.NodeTransformer):
 def visit_Name(self,n):
  n.id=M.get(n.id,n.id);return n
 def visit_arg(self,n):
  n.arg=M.get(n.arg,n.arg);return n
def run(args,kit):
 p=Path('test_s34_minify_fixture.py' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text('def f(role):\n row=role; return row\n')
 s=p.read_text();lines=s.splitlines(keepends=True);changes=[];prev=None
 for z in tokenize.generate_tokens(io.StringIO(s).readline):
  if z.type==tokenize.NAME and z.string in M and not(prev and prev.string=='.'):changes.append((z.start[0]-1,z.start[1],z.end[1],M[z.string]))
  if z.type not in (tokenize.NL,tokenize.NEWLINE,tokenize.INDENT,tokenize.DEDENT,tokenize.COMMENT):prev=z
 for line,a,b,v in reversed(changes):lines[line]=lines[line][:a]+v+lines[line][b:]
 out=''.join(lines);assert ast.dump(Rename().visit(ast.parse(s)))==ast.dump(ast.parse(out));compile(out,str(p),'exec');p.write_text(out);return {'before':len(s),'after':len(out)}