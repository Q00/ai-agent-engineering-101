from pathlib import Path
def run(args,kit):
 p=Path('test_handler_choice_test.py');s=p.read_text(encoding='utf-8')
 s=s.replace("74:['G040fe989'],85:","62:['Gee21123c'],74:['G040fe989'],86:['Gca5eec8c'],85:")
 s=s.replace("and u['expires_at']>time.time() and elapsed<20", "and ((u.get('kind')=='goods' and u.get('expires_at') is None) or (isinstance(u.get('expires_at'),(int,float)) and u['expires_at']>time.time())) and elapsed<20")
 p.write_text(s,encoding='utf-8');return {'ok':True}
