from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_o39_guard_copy.py' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:p.write_text(Path('test_handler_choice_logic.py').read_text())
 s=p.read_text();a='if not unsafe and re.search(r"결제서",t) and re.search(r"부탁|보내|발급",t) and not re.search(r"도\\s*있으면|도\\s*있나요|각각|품목별",t):';assert s.count(a)==1
 s=s.replace(a,a[:-1]+' and not re.search(r"조건\\s*(?:이\\s*확인되면|맞으면|맞는)|[ABC]등급.{0,20}(?:제외|말고)|(?:반찬이나|김치,)",t,re.I):')
 ast.parse(s);p.write_text(s);return {'length':len(s)}
