from pathlib import Path
import ast
def run(args,kit):
 s=Path('tools/customer_handler/logic.py').read_text()
 old="r'(?![가-힣A-Za-z0-9])',t):vocab.add(w)"
 new="r'(?=$|[^가-힣A-Za-z0-9]|(?:을|를|은|는|이|가|과|와|도|으로|에서)(?=$|[^가-힣A-Za-z0-9]))',t):vocab.add(w)"
 assert s.count(old)==1
 s=s.replace(old,new);ast.parse(s)
 Path('test_handler_choice_logic.py').write_text(s)
 return {'length':len(s),'changed':1}
