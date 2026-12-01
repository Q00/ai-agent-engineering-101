from pathlib import Path
def test(run,kit):
 p=Path('test_o39_align_copy.py');p.write_text("def f():\n terms=[q for q in positive if len(q)>=2 and q in name]\n");assert run({},kit)['changed']==1;assert 're.search' in p.read_text()
