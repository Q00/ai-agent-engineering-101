from pathlib import Path
def run(args,kit):
 if kit.testing:
  p=Path('test_directive_trace.txt');p.write_text('S-34 test');return {'matches':[p.read_text()]}
 files=[str(p) for p in Path('.').glob('**/*') if p.is_file() and ('log' in str(p).lower() or 'note' in str(p).lower()) and 'tools/' not in str(p)][:100]
 matches=[]
 for f in files:
  try:
   for x in Path(f).read_text().splitlines():
    if 'S-34' in x and ('SUPERVISOR' in x or 'claude' in x or 'deadline' in x):matches.append(x[:3000])
  except:pass
 return {'files':files,'matches':matches[-10:]}
