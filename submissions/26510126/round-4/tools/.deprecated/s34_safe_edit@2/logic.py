from pathlib import Path
def run(args,kit):
 p=Path('test_s34_edit.py' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:p.write_text('가격|원|한도')
 s=p.read_text(); assert '가격|원|한도' in s; s=s.replace('가격|원|한도',r'\d\s*원|한도'); p.write_text(s); return {'length':len(s)}