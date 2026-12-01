from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();assert 'Q(Y[-2])' in s and "('x',Y[-1])" in s;s=s.replace('Q(Y[-2])','Q(Y[19])').replace("('x',Y[-1])","('x',Y[20])");ast.parse(s);p.write_text(s);return {'length':len(s),'log':'Y[19]','live':'Y[20]'}
