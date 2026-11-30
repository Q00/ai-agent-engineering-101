def test(run,kit):
 assert run({},kit)['updated']
 from pathlib import Path
 s=Path('test_s42_guard.txt').read_text();assert "grade=['INVALID']" in s and 'unresolved=' in s
