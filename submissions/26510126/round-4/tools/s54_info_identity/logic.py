from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_logic.py'); s=p.read_text()
 marker="    lines.append(q+(' 재고 있음 '+str(len(found))+'개: '+' / '.join(dict.fromkeys(info(u) for u in found)) if found else ' 판매 가능 재고 없음'))"
 assert s.count(marker)==1
 add="    if len(asked)==1:\n     weights=re.findall(r'(\\d+(?:\\.\\d+)?)\\s*(kg|g|ml|l)',t,re.I)\n     brands=[b for b in ('후디스',) if b in t]\n     found=[u for u in found if all(b in u.get('name','') for b in brands) and (not weights or any(re.search(re.escape(a)+r'\\s*'+re.escape(b)+r'\\b',u.get('name',''),re.I) for a,b in weights))]\n"
 s=s.replace(marker,add+marker); ast.parse(s)
 out=Path('test_s54_identity_output.py') if kit.testing else p; out.write_text(s)
 return {'ok':True,'length':len(s)}
