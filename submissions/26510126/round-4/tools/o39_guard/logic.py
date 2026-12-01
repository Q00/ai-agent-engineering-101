from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text().replace('if not unsafe and not uncertain_order and re.search','if not unsafe and re.search');s=s.replace("unsafe=bool(re.search(","unsafe=bool(re.search(r'\\d[\\d,]*\\s*(?:천\\s*)?(?:원|크레딧)\\s*안팎',t) or re.search(",1);ast.parse(s)
 if not kit.testing:p.write_text(s)
 return {'length':len(s)}