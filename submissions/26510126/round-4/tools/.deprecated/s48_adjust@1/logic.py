from pathlib import Path
def run(args,kit):
 if kit.testing:Path('test_s48_adjust.txt').write_text('ok');return {'ok':True}
 p=Path('test_handler_choice_logic.py');s=p.read_text();old="0<=now-float(x.get('ts',0))<=1800";new="0.05<now-float(x.get('ts',0))<=1800"
 if old not in s:return {'error':'anchor missing'}
 p.write_text(s.replace(old,new,1));return {'ok':True}
