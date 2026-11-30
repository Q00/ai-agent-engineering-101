from pathlib import Path

def run(args,kit):
 p=Path('test_revert_mixed.txt' if kit.testing else 'test_handler_choice_logic.py')
 before=" and not re.search(r'하겠습니다[.。].{0,80}결제서', text)"
 if kit.testing: p.write_text(before)
 s=p.read_text(); assert before in s
 p.write_text(s.replace(before,'',1))
 return {'reverted':True}
