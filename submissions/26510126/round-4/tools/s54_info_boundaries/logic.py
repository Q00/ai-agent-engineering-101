from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text(); old="if len(w)>=3 and w not in {'국내산','무항생제','프리미엄','상품','냉장','냉동'}:vocab.add(w)";new="if len(w)>=3 and w not in {'국내산','무항생제','프리미엄','상품','냉장','냉동','찌개용','국거리','구이용','볶음용'} and re.search(r'(?<![가-힣A-Za-z0-9])'+re.escape(w)+r'(?![가-힣A-Za-z0-9])',t):vocab.add(w)";assert old in s;s=s.replace(old,new);s=s.replace("found=[u for u in units if term in u.get('name','') and info(u)]","found=[u for u in units if re.search(r'(?<![가-힣A-Za-z0-9])'+re.escape(term)+r'(?![가-힣A-Za-z0-9])',u.get('name','')) and info(u)]");ast.parse(s);Path('test_s54_info_boundaries.py' if kit.testing else str(p)).write_text(s);return {'ok':True}
