from pathlib import Path
def run(args,kit):
 p=Path('tools/customer_handler/logic.py').read_text().replace('|신선|냉장|냉동|보관\\s*상태','|신선|냉동|보관\\s*상태')
 needle="    if approx and norm(approx.group(1)) not in norm(u.get('name','')):continue"
 assert needle in p
 p=p.replace(needle,needle+"\n    if '냉장' in text and '냉장' not in u.get('name',''):continue\n    uses=re.findall(r'[가-힣]{2,6}용',text)\n    if any(x not in u.get('name','') for x in uses if x not in ('가정용','가족용')):continue")
 Path('test_handler_choice_logic.py').write_text(p);Path('test_handler_choice_test.py').write_text(Path('tools/customer_handler/test.py').read_text());return {'ok':True}
