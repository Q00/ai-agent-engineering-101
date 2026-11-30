from pathlib import Path

def patch(s):
 needle="  if len([x for x in ('사탕','과자','마른 김','미역') if x in original_t])>1:buy=False"
 repl="  if len([x for x in ('사탕','과자','마른 김','미역') if x in original_t])>1 and not (re.search(r'소량으로\\s*살\\s*수\\s*있으면',original_t) and len(C)==1):buy=False"
 if s.count(needle)!=1:raise ValueError('guard mismatch')
 return s.replace(needle,repl)
def run(args,kit):
 p=Path('test_s49_sample.txt' if kit.testing else 'test_handler_choice_logic.py')
 s="  if len([x for x in ('사탕','과자','마른 김','미역') if x in original_t])>1:buy=False" if kit.testing else Path('tools/customer_handler/logic.py').read_text()
 s=patch(s)
 if not kit.testing:compile(s,'candidate','exec')
 p.write_text(s)
 return {'ok':True,'file':str(p)}