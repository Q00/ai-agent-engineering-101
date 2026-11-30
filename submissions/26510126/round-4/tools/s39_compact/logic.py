import ast, pathlib

def run(args,kit):
 p=pathlib.Path('test_handler_choice_test.py'); s=p.read_text(); t=ast.parse(s); lines=s.splitlines(keepends=True); seen=set(); remove=[]
 for node in ast.walk(t):
  if isinstance(node, ast.Assert):
   key=ast.dump(node,include_attributes=False)
   if key in seen and node.lineno==node.end_lineno: remove.append(node.lineno)
   seen.add(key)
 for n in sorted(remove,reverse=True):
  line=lines[n-1]
  if line.strip().startswith('assert '): lines[n-1]=''
 out=''.join(lines); ast.parse(out)
 if not kit.testing: p.write_text(out)
 a=pathlib.Path('test_handler_choice_logic.py').stat().st_size
 return {'logic':a,'test':len(out.encode()),'total':a+len(out.encode()),'removed':len(remove)}