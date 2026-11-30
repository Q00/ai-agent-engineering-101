import ast,collections
from pathlib import Path
def run(args,kit):
 p=Path('test_factor_fixture.py' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text("def f():\n return 'repeated-value'+'repeated-value'\n")
 s=p.read_text(); tree=ast.parse(s); cs=collections.Counter(n.value for n in ast.walk(tree) if isinstance(n,ast.Constant) and isinstance(n.value,str)); lines=s.splitlines(keepends=True); edits=[]; defs=[]
 for n,(v,count) in enumerate(cs.items()):
  if count<2:continue
  name='_k'+str(n); literal=repr(v)
  nodes=[x for x in ast.walk(tree) if isinstance(x,ast.Constant) and x.value==v and x.lineno==x.end_lineno and x.lineno>5]
  if len(nodes)*(len(literal)-len(name))<=len(name)+len(literal)+2:continue
  defs.append(name+'='+literal+';')
  for x in nodes:edits.append((x.lineno-1,x.col_offset,x.end_col_offset,name))
 if not defs:return {'before':len(s),'after':len(s)}
 raw=[x.encode() for x in lines]
 for i,a,b,v in sorted(edits,reverse=True):raw[i]=raw[i][:a]+v.encode()+raw[i][b:]
 out=b''.join(raw).decode(); at=out.index('\n',out.index('def test('))+1;out=out[:at]+' '+''.join(defs)+'\n'+out[at:];compile(out,str(p),'exec')
 if len(out)<len(s):p.write_text(out)
 return {'before':len(s),'after':min(len(s),len(out))}
