from pathlib import Path
import ast,collections,tokenize,io

def run(args,kit):
 p=Path('test_o35_alias_fixture.py' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text("def test(run,kit):\n x='repeated_word';y='repeated_word';z='repeated_word'\n")
 s=p.read_text();before=len(s);tree=ast.parse(s);f=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='test'); counts=collections.Counter(x.value for x in ast.walk(f) if isinstance(x,ast.Constant) and isinstance(x.value,str)); candidates=[(v,n) for v,n in counts.items() if n>=2 and (n-1)*len(repr(v))-n-4>0]; candidates.sort(key=lambda x:(x[1]-1)*len(repr(x[0]))-x[1],reverse=True); names=['A'+str(i) for i in range(len(candidates))]; mapping={v:n for (v,_),n in zip(candidates,names)};lines=s.splitlines(keepends=True); offsets=[0]
 for line in lines:offsets.append(offsets[-1]+len(line))
 edits=[]
 for t in tokenize.generate_tokens(io.StringIO(s).readline):
  if t.type==tokenize.STRING:
   try:v=ast.literal_eval(t.string)
   except Exception:continue
   if v in mapping and t.start[0]>f.lineno:edits.append((offsets[t.start[0]-1]+t.start[1],offsets[t.end[0]-1]+t.end[1],mapping[v]))
 for a,b,v in reversed(edits):s=s[:a]+v+s[b:]
 pos=s.index('\n',s.index('def test('))+1;s=s[:pos]+' '+ ';'.join(n+'='+repr(v) for (v,_),n in zip(candidates,names))+'\n'+s[pos:] if candidates else s
 ast.parse(s);p.write_text(s);return {'before':before,'after':len(s),'aliases':len(candidates)}