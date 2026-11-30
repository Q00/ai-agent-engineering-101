from pathlib import Path

def run(args,kit):
 p=Path('test_mixed_fix.txt' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing: p.write_text("    if re.search(r'빵|소보로', text) and any('고기' in str(u.get('name', '')) for u in named):\n",encoding='utf-8')
 s=p.read_text(encoding='utf-8')
 old="    if re.search(r'빵|소보로', text) and any('고기' in str(u.get('name', '')) for u in named):\n"
 new="    if re.search(r'빵|소보로', text) and any('고기' in str(u.get('name', '')) for u in named) and not re.search(r'하겠습니다[.。].{0,80}결제서', text):\n"
 assert old in s
 p.write_text(s.replace(old,new,1),encoding='utf-8')
 return {'ok':True}
