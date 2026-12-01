from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text();a="    if term=='생선' and re.search(r'조리|익힌|바로 먹',t):\n     lines.append('조리된 생선은 확인된 재고가 없습니다.');continue\n";b="    if term=='생선' and re.search(r'조리|익힌|바로 먹',t):\n     found=[u for u in units if any(w in u.get('name','') for w in cats[term]) and re.search(r'구이|조리|익힌',u.get('name','')) and info(u)]\n     lines.append(q+(' 재고 있음 '+str(len(found))+'개: '+' / '.join(dict.fromkeys(info(u) for u in found)) if found else ' 조리된 재고 확인되지 않음'));continue\n"
 assert s.count(a)==1;s=s.replace(a,b);ast.parse(s);Path('test_s54_categories_fix.py' if kit.testing else str(p)).write_text(s);return {'ok':True}
