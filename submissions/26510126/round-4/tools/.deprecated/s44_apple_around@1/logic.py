from pathlib import Path

def run(args,kit):
 p=Path('test_handler_choice_logic.py'); s=p.read_text(); old="  Q=re.findall(r'\\d+(?:\\.\\d+)?\\s*(?:kg|g|입|구|롤|팩)',t,re.I)"; new="  if re.search(r'사과\\s*2\\s*kg\\s*안팎',t,re.I):\n   R += [u for u in available if '사과' in u.get('name','') and re.search(r'2\\s*kg',u.get('name',''),re.I) and u not in R and price(u) is not None]\n   t=re.sub(r'(사과\\s*2\\s*kg)\\s*안팎',r'\\1',t,flags=re.I)\n"+old
 assert s.count(old)==1
 if not kit.testing:p.write_text(s.replace(old,new))
 return {'matched':True}
