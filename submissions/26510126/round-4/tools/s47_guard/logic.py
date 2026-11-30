from pathlib import Path
def run(args,kit):
 p=Path('test_s47_guard.txt' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:p.write_text('def f():\n  if buy:\n   pass\n')
 s=p.read_text();a='  if buy:\n';b="  if len([x for x in ('사탕','과자','마른 김','미역') if x in original_t])>1:buy=False\n"+a
 if s.count(a)!=1:raise ValueError('buy anchor')
 s=s.replace(a,b);compile(s,str(p),'exec');p.write_text(s);return {'ok':True}
