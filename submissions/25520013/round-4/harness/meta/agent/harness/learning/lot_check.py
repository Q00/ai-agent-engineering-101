import sys,subprocess,json,runner,runpy
from pathlib import Path
v=runpy.run_path(str(runner.A/'toolsrc/look/logic.py'))
exec(Path('view.py').read_text(),v)
a=runner.run()
obs=a['info']
ts=obs['ts']
raw=sys.stdin.read().split('OK\n',1)[1].split('13:42',1)[0].strip()
result=v['learned_view']('OK\n'+raw,obs,ts,True,100,[])
print(result)
assert result.count('보정')>=2
assert result.count(' → buy ')==2
assert len(result)<=len(raw)+3
