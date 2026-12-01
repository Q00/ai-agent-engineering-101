from pathlib import Path
import ast

def run(args,kit):
 s=Path('tools/customer_handler/logic.py').read_text()
 s=s.replace("return bool(name and (name in t", "return bool(name and (bool(re.search(r'생계란|계란|달걀',t)) and bool(re.search(r'계란|달걀',name)) or name in t",1)
 s=s.replace("terms=re.findall(r'[가-힣A-Za-z0-9]{2,}',t); lines=", "terms=re.findall(r'[가-힣A-Za-z0-9]{2,}',t); terms += (['계란','달걀'] if re.search(r'생계란|계란|달걀',t) else []); lines=",1)
 ast.parse(s)
 out=Path('test_s52_sample.py' if kit.testing else 'test_handler_choice_logic.py');out.write_text(s)
 return {'ok':True,'bytes':len(s)}
