from pathlib import Path
def test(run,kit):
 p=Path('test_s51_guard_copy.py');p.write_text('  apple=x\n   if len({u.get(\'sku\')\n'); assert run({},kit)['length']>0