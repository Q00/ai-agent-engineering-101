from pathlib import Path
def test(run,kit):
 p=Path('test_origin_guard.py');p.write_text("units=[u for u in inv.get('units',[]) if True]\n");assert run({},kit)['length']>0