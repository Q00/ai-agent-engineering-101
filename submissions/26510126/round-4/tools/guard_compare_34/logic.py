from pathlib import Path

def run(args,kit):
 p=Path('test_guard34_original.py' if kit.testing else 'test_handler_choice_logic.py')
 needle="  if re.search(r'괜찮으면',original_t):buy=False\n"
 if kit.testing:p.write_text(needle)
 s=p.read_text()
 if s.count(needle)!=1:raise ValueError('guard mismatch')
 p.write_text(s.replace(needle,''));return {'ok':True}
