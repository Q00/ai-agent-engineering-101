from pathlib import Path

def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text();old="  if apple_around: clean=re.sub(r'2\\s*kg\\s*안팎','2kg',clean,flags=re.I)\n";assert old in s;s=s.replace(old,'');needle="  bad=re.search(r'안팎|사이즈";assert needle in s;s=s.replace(needle,"  if apple_around: clean=re.sub(r'2\\s*kg\\s*안팎','2kg',clean,flags=re.I)\n"+needle,1);p.write_text(s);return {'fixed':True}
