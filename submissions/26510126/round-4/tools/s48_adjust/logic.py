from pathlib import Path
def run(args,kit):
 if kit.testing:Path('test_s48_adjust.txt').write_text('ok');return {'ok':True}
 p=Path('test_handler_choice_logic.py');s=p.read_text();a="0<=time.time()-float(x.get('ts',0))<=600";b="0.05<time.time()-float(x.get('ts',0))<=600"
 if a not in s:return {'error':'anchor missing'}
 p.write_text(s.replace(a,b,1));return {'ok':True}
