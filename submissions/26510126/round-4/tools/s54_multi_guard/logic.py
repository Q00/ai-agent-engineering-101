from pathlib import Path
import ast
def run(args,kit):
 s=Path('test_handler_choice_logic.py').read_text();a=s.index('  if re.search(r"결제서",t)');b=s.index('   matches=',a);x=s[a:b];x=x.replace('r"말고|제외|안 사고|이나|않|아닌|아니|금지|마세요|말아|보내지|발급하지|없이|없으면|신선|fresh|시간|일\\s*(?','r"안 사고|이나|않|아니|금지|마세요|말아|보내지|발급하지|없이|없으면|신선|fresh|시간|일\\s*(?');s=s[:a]+x+s[b:];ast.parse(s);Path('test_s54_multi_guard.py' if kit.testing else 'test_handler_choice_logic.py').write_text(s);return {'ok':True}
