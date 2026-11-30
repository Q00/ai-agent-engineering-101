from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_s34_trim_fixture.py' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text('    if i==57:v=v and \'찰보리빵\' in n and \'12입\' in n\n')
 s=p.read_text(); a="'찰보리빵' in n and '12입' in n"; b="all(x in n for x in ('찰보리빵','12입'))"; assert s.count(a)==1; s=s.replace(a,b);p.write_text(s);return {'length':len(s)}
