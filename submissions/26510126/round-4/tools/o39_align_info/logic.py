from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_o39_align_copy.py' if kit.testing else 'test_handler_choice_logic.py');s=p.read_text();a="terms=[q for q in positive if len(q)>=2 and q in name]";b="terms=[q for q in positive if len(q)>=2 and re.search(r'(?<![가-힣A-Za-z0-9])'+re.escape(q)+r'(?![가-힣A-Za-z0-9])',name)]";assert s.count(a)==1;s=s.replace(a,b);ast.parse(s);p.write_text(s);return {'length':len(s),'changed':1}
