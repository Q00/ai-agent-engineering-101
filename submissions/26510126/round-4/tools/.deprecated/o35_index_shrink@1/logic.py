import ast,re
from pathlib import Path
def run(args,kit):
 p=Path('test_o35_index_shrink.py' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text('def test():\n Y=[1]*19;print(Y[0],Y[0],Y[0])\n')
 s=p.read_text();counts={int(x):len(re.findall(r'Y\['+x+r'\]',s)) for x in set(re.findall(r'Y\[(\d+)\]',s))};chosen=[i for i,n in counts.items() if n>=3];names='abcdefghijklmno';chosen=chosen[:len(names)]
 if chosen and not kit.testing:
  decl=';'.join(names[j]+'=Y['+str(i)+']' for j,i in enumerate(chosen));s=s.replace(' J=json.loads;', ' '+decl+'\n J=json.loads;')
  for j,i in enumerate(chosen):
   s=s.replace('Y['+str(i)+']',names[j]);s=s.replace(names[j]+'='+names[j],names[j]+'=Y['+str(i)+']',1)
 ast.parse(s);p.write_text(s);return {'length':len(s),'chosen':chosen}
