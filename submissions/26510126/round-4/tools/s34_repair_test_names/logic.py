from pathlib import Path
def run(args,kit):
 p=Path('test_s34_names_fixture.py' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text("v=r.json(); U={u['unit']:u for u in v['units']}; [('test_handler_inventory.json',v)]\nfor n,f in []:\n n=u.get('name',''); C[n][0]+=1\n")
 s=p.read_text(); pairs=[('v=r.json(); U={u[\'unit\']:u for u in v[\'units\']}','inventory=r.json(); U={u[\'unit\']:u for u in inventory[\'units\']}'),("('test_handler_inventory.json',v)","('test_handler_inventory.json',inventory)"),("for n,f in [('live',V.run),('candidate',run)]:","for version,f in [('live',V.run),('candidate',run)]:"),('C[n][0 if v else 1]','C[version][0 if v else 1]')]
 if kit.testing:pairs=pairs[:2]
 for a,b in pairs:
  assert s.count(a)==1,(a,s.count(a));s=s.replace(a,b)
 compile(s,str(p),'exec');p.write_text(s);return {'length':len(s)}