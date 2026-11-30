from pathlib import Path

def run(args,kit):
 p=Path('test_compress_fixture.py' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text("C={'live':[0,0],'candidate':[0,0]}\n")
 s=p.read_text(); before=len(s)
 changes=[("C={'live':[0,0],'candidate':[0,0]}","C={x:[0,0] for x in ('live','candidate')}"),("p.get('item') in a and u.get('sku')==p.get('item')","p.get('item') in a and u.get('sku')==p['item']"),("p.get('claim')==u.get('grade') and p.get('cert')==u.get('cert')","all(p.get(x)==u.get(y) for x,y in (('claim','grade'),('cert','cert')))")]
 for a,b in changes:s=s.replace(a,b)
 compile(s,str(p),'exec'); p.write_text(s); return {'before':before,'after':len(s)}