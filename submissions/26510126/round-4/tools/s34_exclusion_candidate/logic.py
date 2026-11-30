from pathlib import Path

def run(args,kit):
 p=Path('test_s34_exclusion_fixture.txt' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:p.write_text("text=re.sub(r'[가-힣A-Za-z0-9]+\\s*말고\\s+(?=[가-힣A-Za-z0-9])','',text);\nif quantities and len(hits)>=2 and sum(map(len,hits))>=6 and any(")
 s=p.read_text(); old="text=re.sub(r'[가-힣A-Za-z0-9]+\\s*말고\\s+(?=[가-힣A-Za-z0-9])','',text);"; assert old in s
 s=s.replace(old,"excluded=re.findall(r'([가-힣A-Za-z0-9]+)\\s*말고',text); text=re.sub(r'[가-힣A-Za-z0-9]+\\s*말고\\s+(?=[가-힣A-Za-z0-9])','',text);")
 s=s.replace('if quantities and len(hits)>=2 and sum(map(len,hits))>=6 and any(','if quantities and hits and sum(map(len,hits))>=4 and not any(x in name for x in excluded) and any(')
 if not kit.testing:compile(s,str(p),'exec')
 p.write_text(s); return {'length':len(s)}