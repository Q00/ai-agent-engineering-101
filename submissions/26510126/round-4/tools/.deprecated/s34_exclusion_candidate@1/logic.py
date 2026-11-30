from pathlib import Path

def run(args,kit):
 p=Path('test_s34_exclusion_fixture.txt' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:p.write_text("text=str(args.get('text','')); words=re.findall\n맞으면|괜찮으면|안팎|정도|\\d\\s*원\n이하|이상|미만|초과|제외|말고|빼고")
 s=p.read_text(); a="text=str(args.get('text','')); words=re.findall"; b="text=str(args.get('text','')); text=re.sub(r'[가-힣A-Za-z0-9]+\\s*말고\\s+(?=[가-힣A-Za-z0-9])','',text); words=re.findall"; assert a in s; s=s.replace(a,b,1); s=s.replace('맞으면|괜찮으면|안팎|정도|','맞으면|괜찮으면|안팎|',1); compile(s,str(p),'exec') if not kit.testing else None; p.write_text(s); return {'length':len(s)}