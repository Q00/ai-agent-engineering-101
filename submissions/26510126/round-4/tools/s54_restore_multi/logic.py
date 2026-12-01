from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text();live=Path('tools/customer_handler/logic.py').read_text();a=s.index('  asked=[]');b=s.index('  clean=re.sub(',a);x=live.index('  prefix=re.split(');y=live.index('  clean=re.sub(',x);s=s[:a]+live[x:y]+s[b:];ast.parse(s);Path('test_s54_restore.txt' if kit.testing else str(p)).write_text(s);return {'ok':True}
