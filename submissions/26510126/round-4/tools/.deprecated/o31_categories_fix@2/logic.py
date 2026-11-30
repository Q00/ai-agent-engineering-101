from pathlib import Path
def run(a,k):
 p=Path('test_o31_categories_scratch.py' if k.testing else 'test_handler_choice_logic.py')
 old="any(v in u.get('name','') or v in u.get('category','').split('>')[-1] for v in vs)"
 new="any(v in u.get('name','') for v in vs)"
 if k.testing:p.write_text(old)
 s=p.read_text();assert old in s
 p.write_text(s.replace(old,new));return {'bytes':len(p.read_bytes())}
