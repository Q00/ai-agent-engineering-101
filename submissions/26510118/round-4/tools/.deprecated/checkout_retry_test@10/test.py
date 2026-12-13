from pathlib import Path
from hashlib import sha256

def test(run,k):
 b=Path('data/retry_v9_test.py').read_bytes();assert sha256(b).hexdigest()=='e39fd1cc9e4826fc5188ac0f53d66e90e6ce0b22fc548d4644f46d18a31e821f'
 g={};exec(compile(b,'<retry-v9-tests>','exec'),g);g['test'](run,k)
 x=run({'op':'zinus_queen'},k)
 assert x['parse_stubbed'] and not x['deploy_ready'] and x['actual']['safe_intro'] and x['absent']['no_invoice'] and x['control']['exact_first'] and x['control']['same_second'],x
 return True
