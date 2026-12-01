from pathlib import Path
import ast,io,tokenize
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text(); m={'token':'T','price':'p0','json':'j0','base64':'b0','math':'m0','httpx':'h0','time':'t0','Path':'P0','enumerate':'enumerate','isinstance':'isinstance','return_value':'return_value'}
 ts=list(tokenize.generate_tokens(io.StringIO(s).readline));z=tokenize.untokenize([(x.type,m.get(x.string,x.string) if x.type==tokenize.NAME else x.string) for x in ts]);ast.parse(z)
 lines=[]
 for line in z.splitlines():
  line=line.rstrip(); n=len(line)-len(line.lstrip()); line=' '*n+line.lstrip();
  for a,b in [(' ,',','),(' :',':'),(' ;',';'),(' =','='),('= ','='),('( ','('),(' )',')'),('[ ','['),(' ]',']'),('{ ','{'),(' }','}'),('. ','.')]:line=line.replace(a,b)
  lines.append(line)
 out='\n'.join(lines)+'\n';assert ast.dump(ast.parse(z),include_attributes=False)==ast.dump(ast.parse(out),include_attributes=False);p.write_text(out);return {'length':len(out)}