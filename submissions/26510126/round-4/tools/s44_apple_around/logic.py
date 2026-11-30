from pathlib import Path

def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text();needle="   t=re.sub(r'(사과\\s*2\\s*kg)\\s*안팎',r'\\1',t,flags=re.I)";assert needle in s;s=s.replace(needle,needle+"\n   apples={u.get('sku') for u in R if '사과' in u.get('name','') and re.search(r'2\\s*kg',u.get('name',''),re.I)}\n   if len(apples)==1: C.update(apples)",1);p.write_text(s);return {'fixed':True}
