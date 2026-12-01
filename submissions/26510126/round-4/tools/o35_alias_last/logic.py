from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();s=s.replace("q=lambda p:json.loads(Path(p).read_text());g=dict.get;N=lambda x:isinstance(x,T);D=json.dumps", "J=json.loads;Q=Path;M=time.monotonic;q=lambda p:J(Q(p).read_text());g=dict.get;N=lambda x:isinstance(x,T);D=json.dumps")
 s=s.replace('json.loads(base64','J(base64').replace('time.monotonic()','M()').replace('Path(h).write_text','Q(h).write_text');ast.parse(s);p.write_text(s);return {'length':len(s)}
