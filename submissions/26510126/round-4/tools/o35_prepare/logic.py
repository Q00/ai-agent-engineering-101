import json,ast
from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_logic.py')
 return {'files':[str(x) for x in Path('.').glob('test*') if 's51' in x.name or 'choice' in x.name][:80]}
