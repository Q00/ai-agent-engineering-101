from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_trim_more2.py' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text('def test(run,kit):\n a=[a]if isinstance(a,str) else a\n')
 s=p.read_text().replace('a=[a]if isinstance(a,str) else a','a=[a]if type(a)is str else a').replace("r.get(Y[14],'')","g(r,Y[14],'')").replace("d.get(Y[15])","g(d,Y[15])").replace("P.get(Y[12],{})","g(P,Y[12],{})").replace("j.get(l,[None])","g(j,l,[None])").replace("U.get(l,{})","g(U,l,{})").replace("B.get(str(i),[])","g(B,str(i),[])")
 ast.parse(s);p.write_text(s);return {'length':len(s)}