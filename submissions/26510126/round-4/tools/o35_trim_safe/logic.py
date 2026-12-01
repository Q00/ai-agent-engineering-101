from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_o35_trim_safe.py' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text("def test():\n Y=[0]*19;a0=lambda t:{Y[14]:t,'task_id':'x'};a0=lambda t:{'text':t,'task_id':'x'}\n return Y[14]+Y[14]+Y[14]\n")
 s=p.read_text();s=s.replace("a0=lambda t:{Y[14]:t,'task_id':'x'};",'')
 for i in range(19):
  key='Y['+str(i)+']';n=s.count(key);name='_'+str(i)
  if n*(len(key)-len(name))>len(name)+len(key)+2:
   s=s.replace(key,name);s=s.replace(' Y=X[7:];X=X[:7]',' Y=X[7:];X=X[:7];'+name+'=Y['+str(i)+']',1)
 ast.parse(s);p.write_text(s);return {'length':len(s)}