from pathlib import Path

def run(args,kit):
 p=Path('test_handler_choice_logic.py'); needle='   if not isinstance(c,(int,float)):return None\n'; add=needle+"   exp=u.get('expires_at'); urgent=P.get('_urgent_units',{}).get(u.get('unit'))\n   if isinstance(exp,(int,float)) and 0 < exp-now <= 43200 and isinstance(urgent,int) and urgent > 210/.99:return urgent\n"
 s=('def f():\n'+needle+'   return 1\n') if kit.testing else p.read_text()
 if s.count(needle)!=1:return {'ok':False,'reason':'price pattern mismatch'}
 s=s.replace(needle,add); compile(s,'candidate','exec')
 if kit.testing:Path('test_prepare_urgent.txt').write_text(s)
 else:p.write_text(s)
 return {'ok':True,'testing':kit.testing}
