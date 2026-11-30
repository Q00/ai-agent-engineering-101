from pathlib import Path

def run(args,kit):
 p=Path('test_handler_choice_logic.py')
 s=p.read_text(encoding='utf-8')
 marker="    if re.search(r'사이즈|치수|"
 i=s.index(marker)
 s=s[:i]+"    if re.search(r'빵|소보로', text) and any('고기' in str(u.get('name', '')) for u in named):\n        return completed(message + ' 결제할 상품을 하나만 정확히 골라 주세요.' + unchecked)\n"+s[i:]
 p.write_text(s,encoding='utf-8')
 return {'ok': True}
