from pathlib import Path

def run(args,kit):
 src=Path('tools/customer_handler/logic.py').read_text()
 old='price=max(urgent,math.ceil((c+210)/.99))'
 new='price=urgent if urgent>210/.99 else math.ceil((c+210)/.99)'
 n=src.count(old)
 if n!=2:return {'ok':False,'matches':n}
 out=src.replace(old,new);compile(out,'candidate','exec')
 path=Path('test_urgent_candidate_fix.txt' if kit.testing else 'test_handler_choice_logic.py');path.write_text(out)
 return {'ok':True,'matches':n,'path':str(path)}
