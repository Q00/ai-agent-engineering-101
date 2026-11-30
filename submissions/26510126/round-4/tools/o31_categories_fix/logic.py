from pathlib import Path
def run(a,k):
 p=Path('test_o31_categories_scratch.py' if k.testing else 'test_handler_choice_logic.py')
 if k.testing:p.write_text("'육류':('가공육','가공·조리 육류','가공/조리 육류')")
 s=p.read_text();old="'육류':('가공육','가공·조리 육류','가공/조리 육류')";assert old in s
 s=s.replace(old,"'육류':('가공육','가공·조리 육류','가공/조리 육류','양념 돼지갈비')",1);p.write_text(s);return {'bytes':len(s.encode())}
