from pathlib import Path
def test(run,kit):
 p=Path('test_s51_name_copy.py');p.write_text("return bool(name and (name in t or len(words)>=2 and all(w in t for w in words)))");assert run({},kit)['length']>0