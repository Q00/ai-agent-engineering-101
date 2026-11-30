from pathlib import Path

def run(args,kit):
 p=Path('test_s42_grade.txt' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:
  p.write_text("  grade=re.findall(r'([ABC])\\s*등급',clean,re.I)\n  bad=re.search(r'신선|fresh|제외',clean,re.I)\n   if len(grade)>1 or len(amount)>1 or len(hours)>1:return False\n   if grade and u.get('grade')!=grade[0].upper():return False\n")
 s=p.read_text()
 old="  grade=re.findall(r'([ABC])\\s*등급',clean,re.I)"
 new="  grade=re.findall(r'([ABC])\\s*등급',clean,re.I)\n  alternative=re.search(r'\\b([ABC])\\s*(?:등급)?\\s*(?:또는|혹은|or|/)\\s*([ABC])\\s*등급',clean,re.I)\n  if alternative:grade=[alternative.group(1),alternative.group(2)]"
 assert old in s and 'alternative=re.search' not in s
 s=s.replace(old,new,1).replace('신선|fresh|제외','신선|제외',1)
 old2="   if len(grade)>1 or len(amount)>1 or len(hours)>1:return False\n   if grade and u.get('grade')!=grade[0].upper():return False"
 new2="   if len(amount)>1 or len(hours)>1:return False\n   if len(grade)>1 and not alternative:return False\n   if grade and u.get('grade','').upper() not in [x.upper() for x in grade]:return False"
 assert old2 in s
 s=s.replace(old2,new2,1);p.write_text(s)
 return {'updated':True,'path':str(p)}
