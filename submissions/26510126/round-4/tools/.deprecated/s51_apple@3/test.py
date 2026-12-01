from pathlib import Path
def test(run,kit):
 p=Path('test_s51_generalize.py');p.write_text("all(x in u.get('name','') for x in ('경북 부사','가정용 2kg'))");assert run({},kit)['length']>0
