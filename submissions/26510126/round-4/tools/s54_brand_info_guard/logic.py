from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text();needle="    lines.append(q+(' 재고 있음 '+str(len(found))"
 i=s.index(needle); insert="    grades=re.findall(r'([ABC])\\s*등급\\s*(?:만|이상)',t,re.I)\n    weights=re.findall(r'(\\d+(?:\\.\\d+)?)\\s*(kg|g|ml|l)',t,re.I)\n    brands=[w for w in ('후디스',) if w in t]\n    if len(asked)==1:\n     found=[u for u in found if (not grades or u.get('grade','').upper() in [g.upper() for g in grades]) and (not weights or any(re.search(re.escape(a)+r'\\s*'+re.escape(b)+r'\\b',u.get('name',''),re.I) for a,b in weights)) and all(b in u.get('name','') for b in brands)]\n"
 s=s[:i]+insert+s[i:];ast.parse(s);Path('test_s54_brand_guard.py' if kit.testing else str(p)).write_text(s);return {'ok':True}
