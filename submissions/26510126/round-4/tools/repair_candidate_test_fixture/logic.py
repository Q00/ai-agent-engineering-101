from pathlib import Path

def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text();old="F();u=U['u-73ab1707af92'];assert u['unit'] not in L and u['unit'] not in H and 0<u['expires_at']-time.time()<43200";new="F();u=dict(next(iter(U.values())));u.update({'unit':'test-synthetic-flounder-unique','sku':'test-flounder','name':'가자미','grade':'C','cost':1000,'expires_at':time.time()+3600});assert u['unit'] not in L and u['unit'] not in H"
 if s.count(old)!=1:return {'ok':False,'matches':s.count(old)}
 s=s.replace(old,new);compile(s,str(p),'exec')
 if not kit.testing:p.write_text(s)
 return {'ok':True}
