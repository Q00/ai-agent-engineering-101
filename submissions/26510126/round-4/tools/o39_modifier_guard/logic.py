from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_o39_modifier_guard.py' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:
  s="    if core and not uncertain and (not weights):\n     generic_match.append(u)\n"
 else:s=Path('test_handler_choice_logic.py').read_text()
 old='if core and not uncertain and (not weights'
 new="if core and not uncertain and all(w in name for w in re.findall(r'냉장|냉동|찌개용|구이용|볶음용|국거리|국내산|무항생제',t)) and (not weights"
 assert old in s
 s=s.replace(old,new,1)
 if not kit.testing:ast.parse(s)
 p.write_text(s)
 return {'ok':True,'modified':new in s}
