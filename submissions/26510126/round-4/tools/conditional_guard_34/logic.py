from pathlib import Path

def run(args,kit):
 p=Path('test_guard34_sample.txt' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:p.write_text('  if buy:\n   pass\n')
 s=p.read_text();a='  if buy:\n';b="  if re.search(r'괜찮으면',original_t) and re.search(r'(?:이나|거나|또는|혹은|아니면)',original_t):buy=False\n"+a
 if s.count(a)!=1:raise ValueError('buy 위치 불일치')
 p.write_text(s.replace(a,b));return {'ok':True}
