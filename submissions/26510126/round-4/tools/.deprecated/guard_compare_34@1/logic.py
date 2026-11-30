from pathlib import Path

def run(args,kit):
 p=Path('test_guard34_original.py' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:p.write_text("  if '괜찮으면' in original_t:buy=False\n")
 s=p.read_text(); needle="  if '괜찮으면' in original_t:buy=False\n"
 if s.count(needle)!=1:raise ValueError('guard mismatch')
 p.write_text(s.replace(needle,''));return {'removed':True}
