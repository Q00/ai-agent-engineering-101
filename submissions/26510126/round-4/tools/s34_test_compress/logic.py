from pathlib import Path
def run(args,kit):
 p=Path('test_compress_fixture.py' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text("C={x:[0,0] for x in ('live','candidate')}\n")
 s=p.read_text(); n=len(s)
 for a,b in [("C={x:[0,0] for x in ('live','candidate')}","C={'live':[0,0],'candidate':[0,0]}"),("p.get('item') in a and u.get('sku')==p['item']","p.get('item') in a and u.get('sku')==p.get('item')"),("all(p.get(x)==u.get(y) for x,y in (('claim','grade'),('cert','cert')))","p.get('claim')==u.get('grade') and p.get('cert')==u.get('cert')")]:s=s.replace(a,b)
 compile(s,str(p),'exec');p.write_text(s);return {'before':n,'after':len(s)}