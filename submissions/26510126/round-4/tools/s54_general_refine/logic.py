from pathlib import Path
import ast,re
def run(args,kit):
 s=Path('test_handler_choice_logic.py').read_text()
 s=s.replace("if terms and (not weights", "core=[q for q in terms if q not in {'단단한','손질','국내산','냉동','냉장','신선한','소포장','일반','소량'} and not re.search(r'한$',q)]\n    uncertain=bool(re.search(r'특대|대형|소형|[0-9]+\\s*[~～-]\\s*[0-9]+',t))\n    if core and not uncertain and (not weights",1)
 ast.parse(s);Path('test_s54_general_refine.py' if kit.testing else 'test_handler_choice_logic.py').write_text(s);return {'ok':True}
