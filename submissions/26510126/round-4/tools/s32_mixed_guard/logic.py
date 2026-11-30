from pathlib import Path
def run(args,kit):
 p=Path('test_s32_guard.txt' if kit.testing else 'test_handler_choice_logic.py')
 needle="    asked = re.search(r'결제서.{0,30}(부탁|보내|발급|주세요|요청)', text)\n"
 if kit.testing: p.write_text(needle)
 s=p.read_text(); assert s.count(needle)==1
 guard="    if re.search(r'빵|소보로', text) and any('고기' in str(u.get('name', '')) for u in named) and not re.search(r'하겠습니다[.。].{0,80}결제서', text):\n        return completed(message + ' 구매할 상품을 정확히 골라 주세요.' + unchecked)\n"
 p.write_text(s.replace(needle,guard+needle)); return {'ok':True}
