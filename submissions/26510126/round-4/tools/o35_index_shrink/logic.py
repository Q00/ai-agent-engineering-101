import ast,re
from pathlib import Path
def run(args,kit):
 p=Path('test_o35_index_shrink.py' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text('def f(Y):\n return Y[10]+Y[10]+Y[10]\n')
 s=p.read_text(); counts={int(i):s.count('Y['+i+']') for i in set(re.findall(r'Y\[(\d+)\]',s))}; chosen=[i for i,n in counts.items() if n*(len('Y['+str(i)+']')-2)>8];a=ast.parse(s);used={n.id for n in ast.walk(a) if isinstance(n,ast.Name)}; names=['j'+chr(97+i) for i in range(26) if 'j'+chr(97+i) not in used];pairs=list(zip(sorted(chosen),names));
 if pairs:
  for i,n in pairs:s=s.replace('Y['+str(i)+']',n)
  marker=' Y=X[7:];X=X[:7]\n';s=s.replace(marker,marker+' '+','.join(n for i,n in pairs)+'='+','.join('Y['+str(i)+']' for i,n in pairs)+'\n')
 ast.parse(s);p.write_text(s);return {'length':len(s),'pairs':pairs}
