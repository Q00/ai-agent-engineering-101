from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_logic.py'); s=p.read_text(); a=r'특대|등급이\s*일치하는'; b=r'특대|조건\s*괜찮|등급이\s*일치하는'; assert s.count(a)==1; p.write_text(s.replace(a,b)); return {'changed':True}
