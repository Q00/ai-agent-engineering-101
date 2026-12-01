from pathlib import Path
def run(args,kit):
 return [{'path':str(p),'size':p.stat().st_size} for p in Path('.').glob('*') if p.is_file() and ('candidate' in p.name or 'choice' in p.name or 's51' in p.name or 'handler' in p.name)]