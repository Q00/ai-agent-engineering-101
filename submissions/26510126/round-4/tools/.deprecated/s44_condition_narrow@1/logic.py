from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_logic.py'); s=p.read_text(); old=r'|조건\s*(?:괜찮|맞)'; assert s.count(old)==1; p.write_text(s.replace(old,'')); return {'changed':True}
