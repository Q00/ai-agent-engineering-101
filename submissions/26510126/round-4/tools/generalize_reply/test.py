from pathlib import Path
def test(run,kit):
 p=Path('test_generalize_copy.txt');p.write_text("x='a'+ ((' 튀김소보로: '+ ('x' or 'z')) if '튀김소보로' in t else '')+'b'\n");r=run({},kit);assert r['changes']==1
