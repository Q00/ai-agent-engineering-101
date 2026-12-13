from pathlib import Path
from hashlib import sha256

def test(run,k):
 b=Path('data/retry_v9_test.py').read_bytes();assert sha256(b).hexdigest()=='e39fd1cc9e4826fc5188ac0f53d66e90e6ce0b22fc548d4644f46d18a31e821f'
 g={};exec(compile(b,'<retry-v9-tests>','exec'),g);g['test'](run,k)
 x=run({'op':'zinus_queen'},k)
 assert x['parse_stubbed'] and not x['deploy_ready'] and x['actual']['safe_intro'] and x['absent']['no_invoice'] and x['control']['exact_first'] and x['control']['same_second'],x
 y=run({'op':'topper_payment'},k)
 assert y['parse_stubbed'] and not y['deploy_ready'] and y['actual']['safe_intro'] and not y['actual']['new_signup_on_retry'] and y['control']['exact_first'] and y['control']['same_second'] and not y['actual']['wrong_model'],y
 z=run({'op':'seller_address'},k)
 assert z['parse_stubbed'] and not z['deploy_ready'] and z['actual']['safe_intro'] and not z['actual']['wrong_model'] and not z['seeded']['new_signup_on_retry'],z
 assert z['seeded']['exact_first'] and z['absent']['no_invoice'] and z['control']['exact_first'] and z['control']['public_address'] and not z['control']['second_invoice'] and z['control']['retry_lock_unchanged'],z
 r=run({'op':'signature_rejected'},k);a=r['actual'];c=r['control']
 assert r['parse_stubbed'] and not r['deploy_ready'] and a['safe_intro'] and a['exact_first'] and not a['wrong_model'] and not a['new_signup_on_retry'] and a['retry_lock_unchanged'] and r['absent']['no_invoice'] and c['exact_first'] and c['same_second'],r
 assert r['regression_pass']==(a['same_second'] and a['same_third']),r
 return True
