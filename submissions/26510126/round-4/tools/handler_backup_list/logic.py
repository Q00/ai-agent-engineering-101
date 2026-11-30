from pathlib import Path
def run(args,kit):
 return [{'path':str(p),'size':p.stat().st_size} for p in Path('.').glob('*handler*') if p.is_file()]
