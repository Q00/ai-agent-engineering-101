from pathlib import Path
def run(args,kit):
 p=Path('test_s42_grade.txt' if kit.testing else 'test_handler_choice_logic.py')
 s=("  bad=re.search(r'안팎|사이즈|크기|신선|fresh|제외',t)\n   if len(grade)>1 or len(amount)>1 or len(hours)>1:return False\n   if grade and u.get('grade')!=grade[0].upper():return False" if kit.testing else p.read_text())
 s=s.replace('안팎|사이즈|크기|신선|fresh|제외','안팎|사이즈|크기|제외')
 s=s.replace("   if len(grade)>1 or len(amount)>1 or len(hours)>1:return False\n   if grade and u.get('grade')!=grade[0].upper():return False", "   if len(amount)>1 or len(hours)>1:return False\n   if len(grade)>1 and not re.search(r'[ABC]\\s*(?:등급)?\\s*(?:또는|혹은|or|/)\\s*[ABC]',clean,re.I):return False\n   if grade and u.get('grade','').upper() not in [x.upper() for x in grade]:return False")
 p.write_text(s);return {'updated':'len(grade)>1 and not re.search' in s and '크기|제외' in s}
