def test(run,kit):
 r=run({},kit)
 from pathlib import Path
 s=Path(r['path']).read_text(encoding='utf-8')
 assert 'labels_by_text' in s and 'labels.get(i,[])' not in s
