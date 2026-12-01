from pathlib import Path
import ast

def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();start=s.index(" A0=");end=s.index(" S=importlib",start)
 s=s[:start]+''' A0='test_checkout_locks.json';A1='grade';A2='item';A3='min_hours';A4='sku';A5='price';A6='reply'
 q=lambda p:json.loads(Path(p).read_text());g=lambda o,k:o.get(k);N=lambda x:isinstance(x,T)
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7);r.raise_for_status();I=r.json();U={u['unit']:u for u in I['units']}
 P,L,H,B,E=map(q,('prices.json','checkout_locks.json','archive/gen1-20261128/cutover.json','test_o18_labels.json','test_o35_expect.json'));H=H['held']
 R=[json.loads(x)for x in Path('logs/talk.jsonl').read_text().splitlines()if x.strip()];R=[x for x in R if float(x.get('ts',0))>=1795867200];assert len(R)>=117
''' + s[end:]
 ast.parse(s);p.write_text(s);return {'length':len(s)}
