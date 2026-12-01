from pathlib import Path
import ast

def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();old=len(s)
 s=s.replace("q=lambda p:json.loads(Path(p).read_text())", "q=lambda p:json.loads(Path(p).read_text());g=lambda o,k:o.get(k);N=lambda x:isinstance(x,T)")
 s=s.replace("type(e)in T", "N(e)").replace("type(c)in T", "N(c)")
 for obj in ['z','u','p']:
  import re
  s=re.sub(r'\b'+obj+r'\.get\(([^(),]+)\)',lambda m:'g('+obj+','+m.group(1)+')',s)
 ast.parse(s)
 if len(s)<old:p.write_text(s)
 return {'before':old,'after':min(old,len(s))}
