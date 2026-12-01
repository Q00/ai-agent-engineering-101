from pathlib import Path
import ast,re
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text();needle='  def multi_info():\n'; assert needle in s
 s=s.replace(needle,"  asked=[q for q in asked if not re.fullmatch(r'\\d+(?:kg|g|ml|l|개|구|팩|봉)',q,re.I) and not re.search(re.escape(q)+r'\\s*(?:은|는|이|가|을|를)?\\s*(?:말고|제외|빼고|아닌)',t)]\n"+needle,1)
 ast.parse(s);Path('test_s54_filter_info.py' if kit.testing else str(p)).write_text(s);return {'ok':True}
