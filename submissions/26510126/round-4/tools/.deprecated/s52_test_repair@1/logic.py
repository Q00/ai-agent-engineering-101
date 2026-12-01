from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();s=s.replace('assertY[23]in','assert Y[23]in').replace('notg(g(d,Y[15])or{},Z0)','not g(g(d,Y[15])or{},Z0)');s=s.replace("print({'lines':len(R),'counts':C});",'');ast.parse(s);p.write_text(s);return {'length':len(s),'repaired':True}
