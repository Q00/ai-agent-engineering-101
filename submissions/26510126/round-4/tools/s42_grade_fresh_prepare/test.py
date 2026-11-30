def test(run,kit):
 import re
 from pathlib import Path
 assert run({},kit)['updated']
 s=Path('test_s42_grade.txt').read_text()
 assert "alternative=re.search" in s and '신선|제외' in s
 pattern=r'\b([ABC])\s*(?:등급)?\s*(?:또는|혹은|or|/)\s*([ABC])\s*등급'
 for text in ['A 또는 B등급','A등급 또는 B등급','A or B등급']:
  m=re.search(pattern,text,re.I); assert m and [x.upper() for x in m.groups()]==['A','B']
