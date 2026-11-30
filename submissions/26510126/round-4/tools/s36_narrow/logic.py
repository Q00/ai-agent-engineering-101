from pathlib import Path

def run(args,kit):
 p=Path('test_handler_choice_logic.py'); s=p.read_text(); a="buy=not re.search(r'괜찮으면|안팎"; b="buy=not re.search(r'(?<!조건 )맞으면|괜찮으면|안팎"; assert a in s; p.write_text(s.replace(a,b)); return {'ok':True}
