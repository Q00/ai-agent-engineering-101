from pathlib import Path
def run(args,kit):
 p=Path('test_s44_guard.txt' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing: p.write_text(r'조건\s*괜찮|')
 s=p.read_text(); a=r'조건\s*괜찮|'; b=r'조건\s*(?:괜찮|맞)|'
 if b in s: return {'restored':False,'already':True}
 assert s.count(a)==1
 p.write_text(s.replace(a,b)); return {'restored':True}
