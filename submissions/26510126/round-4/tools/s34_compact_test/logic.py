from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();a="    if i==62: valid=";assert s.count(a)==1;s=s.replace(a,"    if i==57: valid=valid and '찰보리빵' in u.get('name','') and '12입' in u.get('name','')\n"+a);p.write_text(s);return {'test_length':len(s)}
def test(run,kit): assert callable(run)