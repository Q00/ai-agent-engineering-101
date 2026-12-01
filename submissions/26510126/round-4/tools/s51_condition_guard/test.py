from pathlib import Path
def test(run,kit):
 Path('test_s51_condition.py').write_text('미개봉|인증|무항생제');assert run({},kit)['length']>0
