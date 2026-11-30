from pathlib import Path
def run(args,kit):
 p=Path('test_s34_edit.py' if kit.testing else 'test_handler_choice_logic.py'); old='맞으면|괜찮으면|안팎|정도|원|크레딧|등급|사이즈|크기|기한|시간|신선|fresh'; new=r'맞으면|괜찮으면|안팎|정도|\d\s*원|크레딧|[ABCabc]\s*등급|사이즈|크기|\d\s*시간|신선|fresh'
 if kit.testing:p.write_text(old)
 s=p.read_text(); assert old in s; s=s.replace(old,new); p.write_text(s); return {'length':len(s)}