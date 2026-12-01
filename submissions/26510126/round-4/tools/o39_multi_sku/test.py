from pathlib import Path
def test(run,kit):
 p=Path('test_o39_multi_copy.py');p.write_text('def f():\n generic_match=[]\n matches=[]\n if True and len({v.get("sku") for v in generic_match})==1: pass\n if len({u.get("sku") for u in matches})==1: pass\n');assert run({},kit)['length']>0;assert 'if matches:' in p.read_text()
